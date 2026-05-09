"""
Match routes — live matches, matches by date, and all per-match sub-resources.
"""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Path, Query, Request

from app.models.schemas import (
    Comment,
    Incident,
    Lineups,
    Match,
    MatchDetails,
    Odds,
    PointByPoint,
    Statistics,
    Votes,
)
from app.services.sofascore import SofaScoreService

router = APIRouter(prefix="/api", tags=["Matches"])

PROXY_BASE = "https://betting.asdasddsgdfgfdsgfj.website/sofascore/image-proxy"
IMG_BASE = "https://img.sofascore.com/api/v1"


def _svc(request: Request) -> SofaScoreService:
    """Shortcut to retrieve the SofaScoreService from app state."""
    return request.app.state.sofascore


# ── Helpers for cleaning upstream data ──────────────────────────────────────


def _country_img(alpha2: str | None) -> tuple[str | None, str | None]:
    """Return (imagePath, proxyImagePath) for a country alpha2 code."""
    if not alpha2:
        return None, None
    img = f"{IMG_BASE}/country/{alpha2}/flag"
    return img, f"{PROXY_BASE}?imagePath={img}"


def _clean_category(raw: dict | None) -> dict | None:
    """Keep only the fields the client needs for a category object."""
    if not raw or not isinstance(raw, dict):
        return raw
    alpha2 = raw.get("alpha2")
    img, proxy = _country_img(alpha2)
    return {
        "id": raw.get("id"),
        "name": raw.get("name"),
        "slug": raw.get("slug"),
        "alpha2": alpha2,
        "imagePath": img,
        "proxyImagePath": proxy,
    }


def _clean_tournament(raw: dict | None) -> dict | None:
    """Keep only id/name/slug/category for the tournament object."""
    if not raw or not isinstance(raw, dict):
        return raw
    return {
        "id": raw.get("id"),
        "name": raw.get("name"),
        "slug": raw.get("slug"),
        "category": _clean_category(raw.get("category")),
    }


def _clean_unique_tournament(raw: dict | None) -> dict | None:
    """Keep only the desired fields for uniqueTournament."""
    if not raw or not isinstance(raw, dict):
        return raw
    t_id = raw.get("id")
    img = f"{IMG_BASE}/unique-tournament/{t_id}/image" if t_id else None
    proxy = f"{PROXY_BASE}?imagePath={img}" if img else None
    return {
        "id": t_id,
        "name": raw.get("name"),
        "slug": raw.get("slug"),
        "imagePath": img,
        "proxyImagePath": proxy,
        "category": _clean_category(raw.get("category")),
        "hasRounds": raw.get("hasRounds"),
    }


def _clean_country(raw: dict | None) -> dict | None:
    """Keep only the desired fields for a country inside a team."""
    if not raw or not isinstance(raw, dict):
        return raw
    alpha2 = raw.get("alpha2")
    img, proxy = _country_img(alpha2)
    return {
        "name": raw.get("name"),
        "slug": raw.get("slug"),
        "alpha2": alpha2,
        "alpha3": raw.get("alpha3"),
        "imagePath": img,
        "proxyImagePath": proxy,
    }


def _clean_team(raw: dict | None) -> dict | None:
    """Keep only the desired fields for homeTeam / awayTeam."""
    if not raw or not isinstance(raw, dict):
        return raw
    t_id = raw.get("id")
    img = f"{IMG_BASE}/team/{t_id}/image" if t_id else None
    proxy = f"{PROXY_BASE}?imagePath={img}" if img else None
    return {
        "id": t_id,
        "name": raw.get("name"),
        "slug": raw.get("slug"),
        "imagePath": img,
        "proxyImagePath": proxy,
        "fullName": raw.get("fullName"),
        "shortName": raw.get("shortName"),
        "nameCode": raw.get("nameCode"),
        "gender": raw.get("gender"),
        "country": _clean_country(raw.get("country")),
        "foundationDateTimestamp": raw.get("foundationDateTimestamp"),
        "manager": raw.get("manager") if raw.get("manager") else [],
        "ranking": raw.get("ranking"),
        "national": raw.get("national"),
        "venue": raw.get("venue") if raw.get("venue") else [],
    }


def _clean_comment(raw: dict | None) -> dict | None:
    """Format comment and inject image paths into the player object."""
    if not raw or not isinstance(raw, dict):
        return raw

    player = raw.get("player")
    cleaned_player = None
    if player and isinstance(player, dict):
        p_id = player.get("id")
        img = f"{IMG_BASE}/player/{p_id}/image" if p_id else None
        proxy = f"{PROXY_BASE}?imagePath={img}" if img else None
        
        country = player.get("country")
        proposed_market_value = player.get("proposedMarketValueRaw") or player.get("proposedMarketValue")
        
        cleaned_player = {
            "id": p_id,
            "name": player.get("name"),
            "slug": player.get("slug"),
            "imagePath": img,
            "proxyImagePath": proxy,
            "shortName": player.get("shortName"),
            "position": player.get("position"),
            "positionsDetailed": player.get("positionsDetailed"),
            "jerseyNumber": player.get("jerseyNumber"),
            "shirtNumber": player.get("shirtNumber"),
            "height": player.get("height"),
            "preferredFoot": player.get("preferredFoot"),
            "gender": player.get("gender"),
            "deceased": player.get("deceased"),
            "dateOfBirthTimestamp": player.get("dateOfBirthTimestamp"),
            "contractUntilTimestamp": player.get("contractUntilTimestamp"),
            "country": _clean_country(country) if country else None,
            "proposedMarketValue": proposed_market_value,
        }

    return {
        "id": raw.get("id"),
        "text": raw.get("text"),
        "timestamp": raw.get("time"),
        "type": raw.get("type"),
        "periodName": raw.get("periodName"),
        "isHome": raw.get("isHome"),
        "player": cleaned_player,
    }


def _clean_status(raw: dict | None) -> dict | None:
    """Keep only the desired fields for match status."""
    if not raw or not isinstance(raw, dict):
        return raw
    status_type = raw.get("type", "")
    is_finished = status_type == "finished"
    is_in_progress = status_type == "inprogress"
    is_started = is_finished or is_in_progress
    is_cancelled = status_type == "cancelled"
    is_postponed = status_type == "postponed"
    return {
        "type": status_type,
        "description": raw.get("description"),
        "isCancelled": is_cancelled,
        "isPostponed": is_postponed,
        "isStarted": is_started,
        "isInProgress": is_in_progress,
        "isFinished": is_finished,
    }


def _clean_season(raw: dict | None) -> dict | None:
    """Keep only the desired fields for season."""
    if not raw or not isinstance(raw, dict):
        return raw
    return {
        "id": raw.get("id"),
        "name": raw.get("name"),
        "year": raw.get("year"),
    }


def _clean_round(raw: dict | None) -> dict | None:
    """Convert roundInfo to the desired round format."""
    if not raw or not isinstance(raw, dict):
        return raw
    return {
        "number": raw.get("round"),
        "name": raw.get("name"),
        "slug": raw.get("slug"),
    }


def _transform_match(raw: dict, sport_dict: dict) -> dict:
    """Transform a single raw upstream match into the desired output format."""
    tournament_raw = raw.get("tournament") or {}
    unique_tournament_raw = tournament_raw.pop("uniqueTournament", None)

    return {
        "id": raw.get("id"),
        "name": raw.get("name"),
        "slug": raw.get("slug"),
        "timestamp": raw.get("startTimestamp"),
        "live": raw.get("live"),
        "time": raw.get("time") if raw.get("time") else {},
        "status": _clean_status(raw.get("status")),
        "sport": sport_dict,
        "tournament": _clean_tournament(tournament_raw),
        "uniqueTournament": _clean_unique_tournament(unique_tournament_raw),
        "season": _clean_season(raw.get("season")),
        "round": _clean_round(raw.get("roundInfo")),
        "homeTeam": _clean_team(raw.get("homeTeam")),
        "awayTeam": _clean_team(raw.get("awayTeam")),
        "homeScore": raw.get("homeScore") if raw.get("homeScore") else {},
        "awayScore": raw.get("awayScore") if raw.get("awayScore") else {},
        "finalResultOnly": raw.get("finalResultOnly", False),
        "venue": raw.get("venue") if raw.get("venue") else [],
    }


# ── Live & Scheduled ───────────────────────────────────────────────────────


@router.get(
    "/live-matches",
    response_model=List[Match],
    summary="Get live matches",
    description="Retrieve all matches currently in progress.",
)
async def get_live_matches(
    request: Request,
    sport_slug: str = Query(
        "football",
        description="Sport slug to filter live matches (e.g. football, basketball)",
    ),
) -> List[Dict[str, Any]]:
    """
    Fetch matches that are currently being played live.

    Returns a list of ``Match`` summaries. Use the match ID to
    drill into details, lineups, statistics, etc.
    """
    matches = await _svc(request).get_live_matches(sport=sport_slug)
    
    sport_dict = {
        "id": 1 if sport_slug.lower() == "football" else 2,
        "name": sport_slug.capitalize(),
        "slug": sport_slug.lower()
    }

    return [_transform_match(m, sport_dict) for m in matches]


@router.get(
    "/matches/by-date",
    response_model=List[Match],
    summary="Get matches by date",
    description="Retrieve all matches scheduled for a specific date.",
)
async def get_matches_by_date(
    request: Request,
    date: str = Query(
        ...,
        description="ISO-8601 date string (YYYY-MM-DD)",
        examples=["2025-06-15"],
    ),
    sport_slug: str = Query(
        "football",
        description="Sport slug to filter matches (e.g. football, basketball)",
    ),
) -> List[Dict[str, Any]]:
    """
    Fetch matches for a given calendar date.

    Parameters
    ----------
    date : str
        Date in ``YYYY-MM-DD`` format.
    """
    matches = await _svc(request).get_matches_by_date(date, sport=sport_slug)
    
    sport_dict = {
        "id": 1 if sport_slug.lower() == "football" else 2,
        "name": sport_slug.capitalize(),
        "slug": sport_slug.lower()
    }

    return [_transform_match(m, sport_dict) for m in matches]


# ── Per-match sub-resources ─────────────────────────────────────────────────


@router.get(
    "/matches/{match_id}/comments",
    response_model=List[Comment],
    summary="Get match comments",
    description="Retrieve editorial or user comments for a match.",
)
async def get_match_comments(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> List[Dict[str, Any]]:
    """Fetch all comments associated with the given match."""
    comments = await _svc(request).get_match_comments(match_id)
    return [_clean_comment(c) for c in comments] if comments else []


def _enrich_match_details(raw: dict | None) -> dict | None:
    """Enrich the raw match details event payload with proxy image paths without dropping extra fields."""
    if not raw or not isinstance(raw, dict):
        return raw

    event = raw.get("event")
    if not event or not isinstance(event, dict):
        return raw

    sport_dict = {}
    t = event.get("tournament")
    if t and isinstance(t, dict):
        cat = t.get("category")
        if cat and isinstance(cat, dict):
            sport = cat.get("sport")
            if sport and isinstance(sport, dict):
                sport_dict = sport

    transformed = _transform_match(event, sport_dict)
    
    # Restore any extra fields from the original event that aren't part of the base transform
    for k, v in event.items():
        if k not in transformed and k not in ("startTimestamp", "roundInfo"):
            transformed[k] = v

    return transformed


@router.get(
    "/matches/{match_id}/details",
    response_model=MatchDetails,
    summary="Get match details",
    description="Retrieve the full detail payload for a single match.",
)
async def get_match_details(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> Dict[str, Any]:
    """Fetch extended details (venue, referee, form …) for a match."""
    data = await _svc(request).get_match_details(match_id)
    return _enrich_match_details(data) or data


@router.get(
    "/matches/{match_id}/incidents",
    response_model=List[Incident],
    summary="Get match incidents",
    description="Retrieve in-match incidents (goals, cards, substitutions …).",
)
async def get_match_incidents(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> List[Dict[str, Any]]:
    """Fetch all incidents that occurred during the match."""
    return await _svc(request).get_match_incidents(match_id)


def _clean_lineup_team(team_lineup: dict | None) -> dict | None:
    """Reorder lineup fields to put formation first and enrich player image paths."""
    if not team_lineup or not isinstance(team_lineup, dict):
        return team_lineup
    
    new_lineup = {}
    if "formation" in team_lineup:
        new_lineup["formation"] = team_lineup.pop("formation")
        
    for k, v in team_lineup.items():
        if k in ("players", "missingPlayers") and isinstance(v, list):
            for p_entry in v:
                player = p_entry.get("player")
                if player and isinstance(player, dict) and player.get("id"):
                    p_id = player["id"]
                    img = f"{IMG_BASE}/player/{p_id}/image"
                    player["imagePath"] = img
                    player["proxyImagePath"] = f"{PROXY_BASE}?imagePath={img}"
        new_lineup[k] = v
        
    return new_lineup


def _enrich_match_lineups(raw: dict | None) -> dict | None:
    """Enrich the match lineups payload."""
    if not raw or not isinstance(raw, dict):
        return raw
    
    if "home" in raw:
        raw["home"] = _clean_lineup_team(raw["home"])
    if "away" in raw:
        raw["away"] = _clean_lineup_team(raw["away"])
        
    return raw


@router.get(
    "/matches/{match_id}/lineups",
    response_model=Lineups,
    summary="Get match lineups",
    description="Retrieve starting and substitute lineups for a match.",
)
async def get_match_lineups(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> Dict[str, Any]:
    """Fetch lineups (starting XI + substitutes) for both teams."""
    data = await _svc(request).get_match_lineups(match_id)
    return _enrich_match_lineups(data) or data


def _parse_fraction(frac_str: str) -> float:
    """Helper to convert '3/4' string into a float."""
    if not frac_str or "/" not in frac_str:
        return 0.0
    try:
        n, d = frac_str.split("/")
        return int(n) / int(d)
    except Exception:
        return 0.0


def _calculate_odds(frac_str: str | None) -> dict | None:
    """Convert fractional odds to decimal and american."""
    if not frac_str:
        return None
    val = _parse_fraction(frac_str)
    if val == 0.0:
        return None
        
    decimal = val + 1
    if decimal >= 2.0:
        american = f"+{int(round(val * 100))}"
    else:
        american = f"-{int(round(100 / val))}"
        
    dec_val = int(decimal) if decimal.is_integer() else round(decimal, 2)
        
    return {
        "fractional": frac_str,
        "decimal": dec_val,
        "american": american
    }


def _clean_odds_markets(raw: dict | None) -> list:
    """Transform the raw odds payload into a simplified list of markets."""
    if not raw or not isinstance(raw, dict):
        return []
        
    markets = raw.get("markets", [])
    if not isinstance(markets, list):
        return []
        
    cleaned = []
    for m in markets:
        if not isinstance(m, dict):
            continue
            
        choices = []
        for c in m.get("choices", []):
            if not isinstance(c, dict):
                continue
                
            choice_obj = {
                "name": c.get("name"),
            }
            
            init_val = _calculate_odds(c.get("initialFractionalValue"))
            if init_val:
                choice_obj["initialValue"] = init_val
                
            curr_val = _calculate_odds(c.get("fractionalValue"))
            if curr_val:
                choice_obj["value"] = curr_val
                
            choices.append(choice_obj)
            
        cleaned.append({
            "name": m.get("marketName"),
            "choiceGroup": m.get("choiceGroup", ""),
            "isLive": m.get("isLive", False),
            "suspended": m.get("suspended", False),
            "group": m.get("marketGroup"),
            "period": m.get("marketPeriod"),
            "choices": choices
        })
        
    return cleaned


@router.get(
    "/matches/{match_id}/odds",
    response_model=List[Dict[str, Any]],
    summary="Get match odds",
    description="Retrieve aggregated betting odds for a match.",
)
async def get_match_odds(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> List[Dict[str, Any]]:
    """Fetch pre-match and live odds from various bookmakers."""
    data = await _svc(request).get_match_odds(match_id)
    return _clean_odds_markets(data)


@router.get(
    "/matches/{match_id}/point-by-point",
    response_model=PointByPoint,
    summary="Get match point by point",
    description="Retrieve point-by-point scoring (tennis, volleyball …).",
)
async def get_match_point_by_point(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> Dict[str, Any]:
    """Fetch granular point-by-point data for set-based sports."""
    return await _svc(request).get_match_point_by_point(match_id)


@router.get(
    "/matches/{match_id}/statistics",
    response_model=Statistics,
    summary="Get match statistics",
    description="Retrieve aggregated match statistics.",
)
async def get_match_statistics(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> Dict[str, Any]:
    """Fetch possession, shots, passes, and other match stats."""
    return await _svc(request).get_match_statistics(match_id)


@router.get(
    "/matches/{match_id}/votes",
    response_model=Votes,
    summary="Get match votes",
    description="Retrieve fan voting results for a match.",
)
async def get_match_votes(
    request: Request,
    match_id: int = Path(..., gt=0, description="Numeric match ID"),
) -> Dict[str, Any]:
    """Fetch community vote tallies for a match."""
    return await _svc(request).get_match_votes(match_id)
