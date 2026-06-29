"""
Pydantic response schemas derived from the SofaScore OpenAPI 3.0 specification.

All fields are ``Optional`` with sensible defaults so that partial upstream
responses are handled gracefully instead of raising validation errors.

Every model uses ``extra="allow"`` so that additional fields from the
SofaScore upstream are preserved in the response rather than being stripped.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ── Base ────────────────────────────────────────────────────────────────────


class SofaScoreBase(BaseModel):
    """
    Base model that allows extra fields from the upstream API.

    This ensures the full richness of the SofaScore response (homeTeam,
    awayTeam, tournament, status, score …) is preserved and returned to
    callers without requiring us to enumerate every possible field.
    """

    model_config = ConfigDict(extra="allow")


# ── Primitive / Leaf Schemas ────────────────────────────────────────────────


class Category(SofaScoreBase):
    """A sport category (e.g. country or region)."""

    id: Optional[int] = Field(default=None, description="Unique category identifier")
    name: Optional[str] = Field(default=None, description="Category display name")


class Sport(SofaScoreBase):
    """A top-level sport (Football, Tennis, Basketball …)."""

    id: Optional[int] = Field(default=None, description="Unique sport identifier")
    name: Optional[str] = Field(default=None, description="Sport display name")


class Tournament(SofaScoreBase):
    """A unique tournament within a category."""

    id: Optional[int] = Field(default=None, description="Unique tournament identifier")
    name: Optional[str] = Field(default=None, description="Tournament display name")
    imagePath: Optional[str] = Field(default=None, description="URL to the tournament image")
    proxyImagePath: Optional[str] = Field(default=None, description="Proxied URL to the tournament image")


class Match(SofaScoreBase):
    """Summary representation of a single match."""

    id: Optional[int] = Field(default=None, description="Unique match identifier")


class Comment(SofaScoreBase):
    """A user or editorial comment on a match."""

    id: Optional[int] = Field(default=None, description="Comment identifier")
    text: Optional[str] = Field(default=None, description="Comment body text")


class MatchDetails(SofaScoreBase):
    """Extended details for a specific match."""

    id: Optional[int] = Field(default=None, description="Match identifier")


class Incident(SofaScoreBase):
    """An in-match incident (goal, card, substitution …)."""

    id: Optional[int] = Field(default=None, description="Incident identifier")
    type: Optional[str] = Field(default=None, description="Incident type descriptor")


class Player(SofaScoreBase):
    """A player participating in a match lineup."""

    id: Optional[int] = Field(default=None, description="Player identifier")
    name: Optional[str] = Field(default=None, description="Player display name")


class Odd(SofaScoreBase):
    """A single betting odd entry."""

    id: Optional[int] = Field(default=None, description="Odd identifier")


class Point(SofaScoreBase):
    """A single point-by-point entry (tennis, volleyball …)."""

    id: Optional[int] = Field(default=None, description="Point identifier")


class Stat(SofaScoreBase):
    """A single match statistic entry."""

    id: Optional[int] = Field(default=None, description="Stat identifier")


class Vote(SofaScoreBase):
    """A fan vote entry for a match."""

    id: Optional[int] = Field(default=None, description="Vote identifier")


class Transfer(SofaScoreBase):
    """A single player transfer record."""

    id: Optional[int] = Field(default=None, description="Transfer identifier")


# ── Composite Schemas ───────────────────────────────────────────────────────


class Lineups(SofaScoreBase):
    """Match lineup information for both teams."""

    id: Optional[int] = Field(default=None, description="Lineup identifier")


class Odds(SofaScoreBase):
    """Aggregated odds for a match."""

    id: Optional[int] = Field(default=None, description="Odds identifier")


class PointByPoint(SofaScoreBase):
    """Point-by-point breakdown of a match."""

    id: Optional[int] = Field(default=None, description="Point-by-point identifier")


class Statistics(SofaScoreBase):
    """Aggregated match statistics."""

    id: Optional[int] = Field(default=None, description="Statistics identifier")


class Votes(SofaScoreBase):
    """Fan vote results for a match."""

    id: Optional[int] = Field(default=None, description="Votes identifier")


class PlayerDetails(SofaScoreBase):
    """Extended details for a single player."""

    id: Optional[int] = Field(default=None, description="Player identifier")
    name: Optional[str] = Field(default=None, description="Player display name")


class TransferHistory(SofaScoreBase):
    """Full transfer history for a player."""

    id: Optional[int] = Field(default=None, description="Transfer history identifier")


# ── Per-90 Analytics Schemas ────────────────────────────────────────────────


class Per90Metrics(BaseModel):
    """A single season's worth of per-90-minute normalised performance metrics."""

    tournament: str = Field(..., description="Tournament name")
    year: str = Field(..., description="Season year")
    team: str = Field(..., description="Team name")
    appearances: int = Field(default=0, description="Total appearances")
    total_minutes: int = Field(default=0, description="Total minutes played")
    rating: float = Field(default=0.0, description="Average match rating")
    goals_per_90: float = Field(default=0.0, description="Goals per 90 minutes")
    assists_per_90: float = Field(default=0.0, description="Assists per 90 minutes")
    expected_goals_per_90: float = Field(default=0.0, description="Expected goals (xG) per 90 minutes")
    expected_assists_per_90: float = Field(default=0.0, description="Expected assists (xA) per 90 minutes")
    shots_per_90: float = Field(default=0.0, description="Total shots per 90 minutes")
    shots_on_target_per_90: float = Field(default=0.0, description="Shots on target per 90 minutes")
    key_passes_per_90: float = Field(default=0.0, description="Key passes per 90 minutes")
    successful_dribbles_per_90: float = Field(default=0.0, description="Successful dribbles per 90 minutes")
    tackles_per_90: float = Field(default=0.0, description="Tackles per 90 minutes")
    interceptions_per_90: float = Field(default=0.0, description="Interceptions per 90 minutes")


class PerformanceResponse(BaseModel):
    """Aggregated per-90 performance analytics across all extracted seasons."""

    player_id: str = Field(..., description="The Sofascore player identifier")
    total_seasons_extracted: int = Field(default=0, description="Number of seasons with data")
    analytics: List[Per90Metrics] = Field(default_factory=list, description="Per-season normalised metrics")
