"""
SofaScore upstream API service layer.

Encapsulates all HTTP communication with the SofaScore REST API behind
a single ``SofaScoreService`` class that is created once during the
FastAPI lifespan and shared across all requests.

Uses ``curl_cffi`` to impersonate a real Chrome browser at the TLS level,
which is required to bypass SofaScore's anti-bot fingerprinting.

Anti-bot bypass strategy
------------------------
1. **Session warmup** — visit the SofaScore homepage first to collect
   cookies (cf_clearance, session tokens) before hitting the API.
2. **Full browser headers** — includes ``Sec-Fetch-*`` headers that
   modern WAFs validate.
3. **Randomised delays** — human-like jitter between requests.
4. **Session rotation** — periodically recreate the session to avoid
   long-lived fingerprint tracking.
5. **Retry with backoff** — exponential backoff with session reset on
   persistent failures.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any, Dict, List, Optional

import httpx
from curl_cffi.requests import AsyncSession

from app.config import get_settings

logger = logging.getLogger(__name__)

# ── Constants ───────────────────────────────────────────────────────────────

# Full set of headers that Chrome sends when navigating to a page.
# These MUST include the Sec-Fetch-* family or SofaScore's WAF will 403.
_BROWSER_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
              "image/avif,image/webp,image/apng,*/*;q=0.8,"
              "application/signed-exchange;v=b3;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Sec-Ch-Ua": '"Chromium";v="130", "Google Chrome";v="130", "Not?A_Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

# Headers sent for XHR/fetch API calls (after the initial page load).
_API_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Referer": "https://www.sofascore.com/",
    "Origin": "https://www.sofascore.com",
    "Sec-Ch-Ua": '"Chromium";v="130", "Google Chrome";v="130", "Not?A_Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-site",
    "X-Requested-With": "XMLHttpRequest",
}

_MAX_RETRIES = 3
_TIMEOUT = 30

# Rotate the session after this many requests to avoid fingerprint tracking
_SESSION_MAX_REQUESTS = 50

# Min/max random delay (seconds) between API calls
_DELAY_MIN = 0.05
_DELAY_MAX = 0.15


class SofaScoreService:
    """
    Async HTTP client for the SofaScore API.

    Uses ``curl_cffi.AsyncSession`` with Chrome TLS impersonation to
    bypass SofaScore's anti-bot fingerprinting.  The session is warmed
    up by visiting the SofaScore main page first, which collects
    cookies that subsequent API requests carry automatically.

    Parameters
    ----------
    base_url : str | None
        Override the upstream base URL (defaults to config value).
    proxy : str | None
        Override the HTTP proxy (defaults to config value).
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        proxy: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        self._base_url: str = (base_url or settings.SOFASCORE_BASE_URL).rstrip("/")
        self._proxy: Optional[str] = proxy or settings.HTTP_PROXY or None
        self._session: Optional[AsyncSession] = None
        self._request_count: int = 0
        self._session_created_at: float = 0.0
        self._warmed_up: bool = False

        if self._proxy:
            logger.info("SofaScoreService configured with proxy: %s", self._proxy)
        else:
            logger.info("SofaScoreService configured WITHOUT proxy (direct connection)")

    # ── Lifecycle ───────────────────────────────────────────────────────

    async def _create_session(self) -> AsyncSession:
        """Create a fresh curl_cffi AsyncSession with Chrome impersonation."""
        kwargs: Dict[str, Any] = {
            "impersonate": "chrome",
            "headers": _BROWSER_HEADERS,
            "timeout": _TIMEOUT,
            # Do not let libcurl silently pick up HTTP(S)_PROXY/ALL_PROXY
            # from the container environment.  Those variables are often
            # injected by Docker/CI and can point at an authenticated proxy
            # that this service is not allowed to use (HTTP 407).  Proxy
            # routing is controlled explicitly by the application setting
            # below.
            "trust_env": False,
        }
        if self._proxy:
            # curl_cffi supports the singular `proxy` argument for one
            # proxy used for both HTTP and HTTPS.  Keep the configured value
            # explicit so it is not overridden by environment discovery.
            kwargs["proxy"] = self._proxy
        session = AsyncSession(**kwargs)
        self._session_created_at = time.monotonic()
        self._request_count = 0
        self._warmed_up = False
        logger.info("curl_cffi AsyncSession created (impersonate=chrome)")
        return session

    async def _ensure_session(self) -> AsyncSession:
        """Lazily create and warm up the session (must be inside event loop)."""
        if self._session is None:
            self._session = await self._create_session()

        # Rotate if we've made too many requests on this session
        if self._request_count >= _SESSION_MAX_REQUESTS:
            logger.info(
                "Rotating session after %d requests", self._request_count
            )
            await self._rotate_session()

        return self._session

    async def _warmup(self, session: AsyncSession) -> None:
        """
        Visit the SofaScore homepage to collect cookies and session tokens.

        This mimics a real user opening the website before making API calls.
        The cookies (e.g. cf_clearance, __cf_bm) are stored in the session
        and automatically sent with subsequent API requests.
        """
        if self._warmed_up:
            return

        try:
            logger.info("Warming up session — visiting sofascore.com …")
            resp = await session.get(
                "https://www.sofascore.com/",
                headers=_BROWSER_HEADERS,
            )
            logger.info(
                "Warmup response: %d, cookies: %s",
                resp.status_code,
                list(session.cookies.keys()) if hasattr(session, 'cookies') and session.cookies else "none",
            )
            # Brief pause after warmup
            await asyncio.sleep(random.uniform(0.3, 0.6))
            self._warmed_up = True
        except Exception as exc:
            logger.warning("Session warmup failed (non-fatal): %s", exc)
            # Still mark as warmed up so we don't keep retrying
            self._warmed_up = True

    async def _rotate_session(self) -> None:
        """Close the current session and create a fresh one."""
        if self._session is not None:
            try:
                await self._session.close()
            except Exception:
                pass
        self._session = await self._create_session()

    async def close(self) -> None:
        """Gracefully close the underlying HTTP session."""
        if self._session is not None:
            await self._session.close()
            self._session = None
            self._warmed_up = False
            logger.info("SofaScoreService HTTP session closed")

    # ── Generic request helper ──────────────────────────────────────────

    async def _get(self, path: str, **params: Any) -> Any:
        """
        Perform a GET request against the upstream API with retries.

        Re-raises failures as ``httpx`` exceptions so that the global
        FastAPI exception handlers (502 Bad Gateway) work unchanged.

        Raises
        ------
        httpx.HTTPStatusError
            If the upstream returns a non-2xx response.
        httpx.HTTPError
            On network-level failures (timeout, DNS, etc.).
        """
        session = await self._ensure_session()

        # Warm up session on first request (collects cookies)
        await self._warmup(session)

        url = f"{self._base_url}{path}"

        # Human-like delay between requests
        delay = random.uniform(_DELAY_MIN, _DELAY_MAX)
        await asyncio.sleep(delay)

        last_exc: Optional[Exception] = None
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                response = await session.get(
                    url,
                    params=params or None,
                    headers=_API_HEADERS,
                )

                if response.status_code >= 400:
                    logger.warning(
                        "Upstream %s → %d (attempt %d/%d)",
                        path, response.status_code, attempt, _MAX_RETRIES,
                    )

                    # On 403, rotate the session before retrying —
                    # the current session's fingerprint is burned.
                    if response.status_code == 403 and attempt < _MAX_RETRIES:
                        logger.info(
                            "Got 403 — rotating session before retry %d",
                            attempt + 1,
                        )
                        await self._rotate_session()
                        session = self._session
                        await self._warmup(session)
                        await asyncio.sleep(random.uniform(2.0, 5.0))
                        continue

                    # Convert to httpx error for the global handler
                    mock_request = httpx.Request("GET", url)
                    mock_response = httpx.Response(
                        status_code=response.status_code,
                        request=mock_request,
                        content=response.content,
                    )
                    error = httpx.HTTPStatusError(
                        message=f"Upstream returned {response.status_code}",
                        request=mock_request,
                        response=mock_response,
                    )

                    if response.status_code < 500 or attempt == _MAX_RETRIES:
                        raise error
                    else:
                        raise Exception(f"Upstream {response.status_code} error")

                self._request_count += 1
                return response.json()

            except httpx.HTTPStatusError:
                raise  # Propagate 4xx immediately, or 5xx on final attempt

            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Network error on %s (attempt %d/%d): %s",
                    path, attempt, _MAX_RETRIES, exc,
                )
                if attempt < _MAX_RETRIES:
                    backoff = (2 ** attempt) + random.uniform(0, 1)
                    logger.info("Backing off %.1fs before retry …", backoff)
                    await asyncio.sleep(backoff)
                    # On network errors, rotate the session
                    await self._rotate_session()
                    session = self._session
                    await self._warmup(session)

        # All retries exhausted on network errors — reset session
        await self.close()

        raise httpx.HTTPError(
            f"Failed after {_MAX_RETRIES} retries: {last_exc}"
        )

    # ── Metadata endpoints ──────────────────────────────────────────────

    async def get_categories(self, sport: str = "football") -> List[Dict[str, Any]]:
        """Fetch all categories for a given sport from ``GET /api/v1/sport/{sport}/categories``."""
        sport_slug = sport.lower().replace(" ", "-")
        data = await self._get(f"/api/v1/sport/{sport_slug}/categories")
        return data if isinstance(data, list) else data.get("categories", [data])

    async def get_sports(self) -> List[Dict[str, Any]]:
        """
        Return all available sports on SofaScore.

        SofaScore does not expose a single 'list all sports' endpoint.
        The sports below are enumerated and verified against the upstream.
        """
        return [
            {"id": 1, "name": "Football", "slug": "football"},
            {"id": 2, "name": "Basketball", "slug": "basketball"},
            {"id": 5, "name": "Tennis", "slug": "tennis"},
            {"id": 62, "name": "Cricket", "slug": "cricket"},
            {"id": 64, "name": "Baseball", "slug": "baseball"},
            {"id": 11, "name": "Motorsport", "slug": "motorsport"},
            {"id": 12, "name": "Rugby", "slug": "rugby"},
            {"id": 23, "name": "Volleyball", "slug": "volleyball"},
            {"id": 6, "name": "Handball", "slug": "handball"},
            {"id": 63, "name": "American Football", "slug": "american-football"},
            {"id": 72, "name": "Table Tennis", "slug": "table-tennis"},
            {"id": 73, "name": "Esports", "slug": "esports"},
        ]

    async def get_category_tournaments(
        self, category_id: int
    ) -> List[Dict[str, Any]]:
        """Fetch unique tournaments for a given category."""
        data = await self._get(
            f"/api/v1/category/{category_id}/unique-tournaments"
        )
        return data if isinstance(data, list) else data.get("groups", [data])

    # ── Match endpoints ─────────────────────────────────────────────────

    async def get_live_matches(self, sport: str = "football") -> List[Dict[str, Any]]:
        """Fetch currently live matches."""
        sport_slug = sport.lower().replace(" ", "-")
        data = await self._get(f"/api/v1/sport/{sport_slug}/events/live")
        return data if isinstance(data, list) else data.get("events", [data])

    async def get_matches_by_date(self, date: str, sport: str = "football") -> List[Dict[str, Any]]:
        """Fetch matches scheduled for a specific ISO date (YYYY-MM-DD)."""
        sport_slug = sport.lower().replace(" ", "-")
        try:
            data = await self._get(
                f"/api/v1/sport/{sport_slug}/scheduled-events/{date}"
            )
            return data if isinstance(data, list) else data.get("events", [data])
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return []
            raise

    async def get_match_comments(self, match_id: int) -> List[Dict[str, Any]]:
        """Fetch editorial comments for a match."""
        data = await self._get(f"/api/v1/event/{match_id}/comments")
        return data if isinstance(data, list) else data.get("comments", [data])

    async def get_match_details(self, match_id: int) -> Dict[str, Any]:
        """Fetch full details for a single match."""
        data = await self._get(f"/api/v1/event/{match_id}")
        return data if isinstance(data, dict) else data

    async def get_match_incidents(self, match_id: int) -> List[Dict[str, Any]]:
        """Fetch incidents (goals, cards, subs) for a match."""
        data = await self._get(f"/api/v1/event/{match_id}/incidents")
        return data if isinstance(data, list) else data.get("incidents", [data])

    async def get_match_lineups(self, match_id: int) -> Dict[str, Any]:
        """Fetch lineups for a match."""
        data = await self._get(f"/api/v1/event/{match_id}/lineups")
        return data if isinstance(data, dict) else data

    async def get_match_odds(self, match_id: int) -> Dict[str, Any]:
        """Fetch betting odds for a match."""
        data = await self._get(f"/api/v1/event/{match_id}/odds/1/all")
        return data if isinstance(data, dict) else data

    async def get_match_point_by_point(self, match_id: int) -> Dict[str, Any]:
        """Fetch point-by-point data (tennis, volleyball …)."""
        data = await self._get(f"/api/v1/event/{match_id}/point-by-point")
        return data if isinstance(data, dict) else data

    async def get_match_statistics(self, match_id: int) -> Dict[str, Any]:
        """Fetch aggregated statistics for a match."""
        data = await self._get(f"/api/v1/event/{match_id}/statistics")
        return data if isinstance(data, dict) else data

    async def get_match_votes(self, match_id: int) -> Dict[str, Any]:
        """Fetch fan votes for a match."""
        data = await self._get(f"/api/v1/event/{match_id}/votes")
        return data if isinstance(data, dict) else data

    # ── Player endpoints ────────────────────────────────────────────────

    async def get_player_details(self, player_id: int) -> Dict[str, Any]:
        """Fetch extended details for a player."""
        data = await self._get(f"/api/v1/player/{player_id}")
        return data if isinstance(data, dict) else data

    async def get_player_transfer_history(
        self, player_id: int
    ) -> Dict[str, Any]:
        """Fetch the complete transfer history for a player."""
        data = await self._get(f"/api/v1/player/{player_id}/transfer-history")
        return data if isinstance(data, dict) else data

    async def get_player_statistics(self, player_id: int) -> Dict[str, Any]:
        """Fetch historical season statistics for a player."""
        data = await self._get(f"/api/v1/player/{player_id}/statistics")
        return data if isinstance(data, dict) else data
