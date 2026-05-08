"""
Metadata routes — Categories, Sports, and Tournaments.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Path, Query, Request

from app.models.schemas import Category, Sport, Tournament
from app.services.sofascore import SofaScoreService

router = APIRouter(prefix="/api", tags=["Metadata"])


# ── Dependencies ────────────────────────────────────────────────────────────
# The SofaScoreService instance is attached to app.state during lifespan.
# Each route retrieves it via request.app.state (see helper below).


def _svc(request: Request) -> SofaScoreService:
    """Shortcut to retrieve the SofaScoreService from app state."""
    return request.app.state.sofascore


# ── Routes ──────────────────────────────────────────────────────────────────


@router.get(
    "/categories",
    response_model=List[Category],
    summary="Get all categories",
    description="Retrieve every available category from the SofaScore API.",
)
async def get_categories(
    request: Request,
    sport: str = Query("football", description="Sport slug (e.g. football, tennis)"),
    slug: Optional[str] = Query(None, description="Filter categories by exact slug"),
) -> List[Dict[str, Any]]:
    """
    Fetch and return all sport categories.

    Categories typically represent countries or regions
    (e.g. England, Spain, International).
    """
    categories = await _svc(request).get_categories(sport=sport)
    if slug:
        categories = [c for c in categories if c.get("slug") == slug]
    return categories


@router.get(
    "/sports",
    response_model=List[Sport],
    summary="Get all sports",
    description="Retrieve every sport supported by SofaScore.",
)
async def get_sports(request: Request) -> List[Dict[str, Any]]:
    """
    Fetch and return all sports.

    Each sport (Football, Tennis, Basketball …) serves as the
    top-level grouping for categories and tournaments.
    """
    return await _svc(request).get_sports()


@router.get(
    "/categories/{category_id}/tournaments",
    response_model=List[Tournament],
    summary="Get category tournaments",
    description="Retrieve unique tournaments belonging to the specified category.",
)
async def get_category_tournaments(
    request: Request,
    category_id: int = Path(
        ..., gt=0, description="Numeric ID of the category"
    ),
) -> List[Dict[str, Any]]:
    """
    Fetch all unique tournaments for a given category.

    Parameters
    ----------
    category_id : int
        The SofaScore category ID (must be > 0).
    """
    groups = await _svc(request).get_category_tournaments(category_id)
    
    # Inject image URLs for each tournament within the groups
    for group in groups:
        for t in group.get("uniqueTournaments", []):
            t_id = t.get("id")
            if t_id is not None:
                img_path = f"https://img.sofascore.com/api/v1/unique-tournament/{t_id}/image"
                t["imagePath"] = img_path
                t["proxyImagePath"] = f"https://betting.asdasddsgdfgfdsgfj.website/sofascore/image-proxy?url={img_path}"
                
            if "category" in t and isinstance(t["category"], dict):
                t["category"].pop("sport", None)
                
    return groups
