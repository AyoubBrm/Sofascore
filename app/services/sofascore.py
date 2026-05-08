"""
SofaScore upstream API service layer.

Encapsulates all HTTP communication with the SofaScore REST API behind
a single ``SofaScoreService`` class that is created once during the
FastAPI lifespan and shared across all requests.

Uses ``curl_cffi`` to impersonate a real Chrome browser at the TLS level,
which is required to bypass SofaScore's anti-bot fingerprinting.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

import httpx
from curl_cffi.requests import AsyncSession

from app.config import get_settings

logger = logging.getLogger(__name__)

# ── Constants ───────────────────────────────────────────────────────────────

_DEFAULT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "no-cache",
    "Referer": "https://www.sofascore.com/",
    "Origin": "https://www.sofascore.com",
}

_MAX_RETRIES = 3
_TIMEOUT = 30


class SofaScoreService:
    """
    Async HTTP client for the SofaScore API.

    Uses ``curl_cffi.AsyncSession`` with Chrome TLS impersonation to
    bypass SofaScore's anti-bot fingerprinting. Falls back to standard
    ``httpx`` error types so that the global FastAPI exception handlers
    continue to work.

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

        if self._proxy:
            logger.info("SofaScoreService configured with proxy: %s", self._proxy)
        else:
            logger.info("SofaScoreService configured WITHOUT proxy (direct connection)")

    # ── Lifecycle ───────────────────────────────────────────────────────

    async def _ensure_session(self) -> AsyncSession:
        """Lazily create the async session (must be called inside event loop)."""
        if self._session is None:
            kwargs: Dict[str, Any] = {
                "impersonate": "chrome",
                "headers": _DEFAULT_HEADERS,
                "timeout": _TIMEOUT,
            }
            if self._proxy:
                kwargs["proxies"] = {
                    "http": self._proxy,
                    "https": self._proxy,
                }
            self._session = AsyncSession(**kwargs)
            logger.info("curl_cffi AsyncSession created (impersonate=chrome)")
        return self._session

    async def close(self) -> None:
        """Gracefully close the underlying HTTP session."""
        if self._session is not None:
            await self._session.close()
            self._session = None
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
        url = f"{self._base_url}{path}"

        last_exc: Optional[Exception] = None
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                response = await session.get(url, params=params or None)

                if response.status_code >= 400:
                    logger.warning(
                        "Upstream %s → %d (attempt %d/%d)",
                        path, response.status_code, attempt, _MAX_RETRIES,
                    )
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
                    await asyncio.sleep(1.0 * attempt)

        # All retries exhausted on network errors — reset session to clear DNS issues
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
        data = await self._get(
            f"/api/v1/sport/{sport_slug}/scheduled-events/{date}"
        )
        return data if isinstance(data, list) else data.get("events", [data])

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
