"""
Player routes — details, transfer history, and per-90 analytics.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Path, Request

from app.models.schemas import PlayerDetails, Per90Metrics, PerformanceResponse, TransferHistory
from app.services.sofascore import SofaScoreService
from app.routes.matches import _clean_team, _country_img, IMG_BASE, PROXY_BASE

router = APIRouter(prefix="/api", tags=["Players"])


def _svc(request: Request) -> SofaScoreService:
    """Shortcut to retrieve the SofaScoreService from app state."""
    return request.app.state.sofascore


# ── Per-90 helpers ──────────────────────────────────────────────────────────


def _compute_per_90(stat_value: Optional[float], minutes: int) -> float:
    """Safe calculation for normalization over a 90-minute standard match window."""
    if not stat_value or minutes == 0:
        return 0.0
    return round((stat_value / minutes) * 90, 2)


def _process_statistics_payload(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Transforms raw tournament records into normalized analytical entries."""
    seasons_data = payload.get("seasons", [])
    analytics_records = []

    for season in seasons_data:
        stats = season.get("statistics", {})
        minutes = stats.get("minutesPlayed", 0)

        # Omit records where the player registered no time on the pitch
        if not minutes or minutes == 0:
            continue

        analytics_records.append({
            "tournament": season.get("uniqueTournament", {}).get("name", "Unknown"),
            "year": season.get("year", "Unknown"),
            "team": season.get("team", {}).get("name", "Unknown"),
            "appearances": stats.get("appearances", 0),
            "total_minutes": minutes,
            "rating": round(stats.get("rating", 0.0), 2),
            "goals_per_90": _compute_per_90(stats.get("goals"), minutes),
            "assists_per_90": _compute_per_90(stats.get("assists"), minutes),
            "expected_goals_per_90": _compute_per_90(stats.get("expectedGoals"), minutes),
            "expected_assists_per_90": _compute_per_90(stats.get("expectedAssists"), minutes),
            "shots_per_90": _compute_per_90(stats.get("totalShots"), minutes),
            "shots_on_target_per_90": _compute_per_90(stats.get("shotsOnTarget"), minutes),
            "key_passes_per_90": _compute_per_90(stats.get("keyPasses"), minutes),
            "successful_dribbles_per_90": _compute_per_90(stats.get("successfulDribbles"), minutes),
            "tackles_per_90": _compute_per_90(stats.get("tackles"), minutes),
            "interceptions_per_90": _compute_per_90(stats.get("interceptions"), minutes),
        })

    return analytics_records


# ── Routes ──────────────────────────────────────────────────────────────────


@router.get(
    "/players/{player_id}/details",
    response_model=PlayerDetails,
    summary="Get player details",
    description="Retrieve extended biographical and career details for a player.",
)
async def get_player_details(
    request: Request,
    player_id: int = Path(..., gt=0, description="Numeric player ID"),
) -> Dict[str, Any]:
    """
    Fetch full profile data for a single player.

    Includes name, nationality, position, height, preferred foot, etc.
    """
    data = await _svc(request).get_player_details(player_id)
    return _enrich_player_details(data) or data


def _enrich_player_details(raw: dict | None) -> dict | None:
    """Enrich the player payload with proxy image paths and flatten it."""
    if not raw or not isinstance(raw, dict):
        return raw
        
    player = raw.get("player")
    if not player or not isinstance(player, dict):
        return raw
        
    p_id = player.get("id")
    if p_id:
        img = f"{IMG_BASE}/player/{p_id}/image"
        player["imagePath"] = img
        player["proxyImagePath"] = f"{PROXY_BASE}?imagePath={img}"
        
    # Country
    country = player.get("country")
    if country and isinstance(country, dict):
        alpha2 = country.get("alpha2")
        img, proxy = _country_img(alpha2)
        country["imagePath"] = img
        country["proxyImagePath"] = proxy
        
    # Proposed market value
    pmv_raw = player.pop("proposedMarketValueRaw", None)
    if pmv_raw:
        player["proposedMarketValue"] = pmv_raw
        
    # Team
    team = player.get("team")
    if team and isinstance(team, dict):
        player["team"] = _clean_team(team)
        
    return player


def _enrich_transfer_history(raw: dict | None) -> list:
    """Extract transfer history and enrich transferFrom/transferTo teams."""
    if not raw or not isinstance(raw, dict):
        return []
        
    history = raw.get("transferHistory", [])
    if not isinstance(history, list):
        return []
        
    cleaned_history = []
    for transfer in history:
        if not isinstance(transfer, dict):
            continue
            
        # Drop player object since it's redundant here
        transfer.pop("player", None)
        
        # Clean teams
        t_from = transfer.get("transferFrom")
        if t_from and isinstance(t_from, dict):
            transfer["transferFrom"] = _clean_team(t_from)
            
        t_to = transfer.get("transferTo")
        if t_to and isinstance(t_to, dict):
            transfer["transferTo"] = _clean_team(t_to)
            
        cleaned_history.append(transfer)
        
    return cleaned_history


@router.get(
    "/players/{player_id}/transfer-history",
    response_model=List[Dict[str, Any]],
    summary="Get player transfer history",
    description="Retrieve the complete transfer history for a player.",
)
async def get_player_transfer_history(
    request: Request,
    player_id: int = Path(..., gt=0, description="Numeric player ID"),
) -> List[Dict[str, Any]]:
    """
    Fetch chronological list of transfers for a player.

    Each entry contains the source club, destination club, fee, and date.
    """
    data = await _svc(request).get_player_transfer_history(player_id)
    return _enrich_transfer_history(data)


@router.get(
    "/players/{player_id}/analytics",
    response_model=PerformanceResponse,
    summary="Get player per-90 analytics",
    description=(
        "Extract a player's historical statistics and normalise cumulative "
        "data into per-90-minute performance metrics across all seasons."
    ),
)
async def get_player_analytics(
    request: Request,
    player_id: int = Path(..., gt=0, description="Numeric player ID"),
) -> Dict[str, Any]:
    """
    Fetch season-by-season statistics for a player and return normalised
    per-90-minute metrics (goals, assists, xG, xA, shots, tackles, etc.).

    Seasons where the player had zero minutes are excluded.
    """
    raw_payload = await _svc(request).get_player_statistics(player_id)
    analytics_data = _process_statistics_payload(raw_payload)

    return {
        "player_id": str(player_id),
        "total_seasons_extracted": len(analytics_data),
        "analytics": analytics_data,
    }
