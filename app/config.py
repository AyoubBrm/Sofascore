"""
Application configuration via pydantic-settings.

Reads environment variables (or .env file) and exposes a cached
Settings singleton used throughout the application.
"""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the SofaScore FastAPI wrapper."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── SofaScore upstream ──────────────────────────────────────────────
    SOFASCORE_BASE_URL: str = "https://api.sofascore.com"

    # ── Proxy (optional) ───────────────────────────────────────────────
    HTTP_PROXY: Optional[str] = None

    # ── PostgreSQL ─────────────────────────────────────────────────────
    POSTGRES_DB: str = "sofascore_db"
    POSTGRES_USER: str = "sofascore_usr"
    POSTGRES_PASSWORD: str = "changeme"

    # ── Application ────────────────────────────────────────────────────
    DEBUG: bool = True

    @property
    def database_url(self) -> str:
        """Construct the async PostgreSQL DSN for SQLAlchemy."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:"
            f"{self.POSTGRES_PASSWORD}@db:5432/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read once at startup)."""
    return Settings()
