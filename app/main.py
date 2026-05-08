"""
FastAPI application entry point.

Creates the app with lifespan management, global exception handling,
and includes all route modules. The SofaScoreService is initialised
once at startup and torn down on shutdown via the async lifespan
context manager.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.routes import matches, metadata, players
from app.services.sofascore import SofaScoreService

# ── Logging ─────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan ────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Manage application-wide resources.

    * **Startup** — instantiate ``SofaScoreService`` (shared httpx client).
    * **Shutdown** — gracefully close the HTTP client.
    """
    logger.info("Starting SofaScore FastAPI wrapper …")
    service = SofaScoreService()
    app.state.sofascore = service
    yield
    await service.close()
    logger.info("SofaScore FastAPI wrapper shut down cleanly.")


# ── Application ─────────────────────────────────────────────────────────────

app = FastAPI(
    title="SofaScore API Wrapper",
    description=(
        "A high-performance FastAPI proxy for the SofaScore Live Sports API.  "
        "Provides validated JSON responses, automatic Swagger documentation, "
        "and optional upstream proxy support."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {
            "name": "Health",
            "description": "Application health and readiness probes.",
        },
        {
            "name": "Metadata",
            "description": "Categories, sports, and tournaments.",
        },
        {
            "name": "Matches",
            "description": "Live matches, scheduled matches, and per-match sub-resources.",
        },
        {
            "name": "Players",
            "description": "Player profiles and transfer histories.",
        },
    ],
)

# ── CORS Middleware ─────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Global Exception Handlers ──────────────────────────────────────────────


@app.exception_handler(httpx.HTTPStatusError)
async def _upstream_status_error(
    request: Request, exc: httpx.HTTPStatusError
) -> JSONResponse:
    """
    Catch non-2xx responses from the upstream SofaScore API and translate
    them into a 200 OK response with an error payload.
    """
    logger.error(
        "Upstream HTTP error — %s %s → %d",
        exc.request.method,
        exc.request.url,
        exc.response.status_code,
    )
    
    status_code = exc.response.status_code
    error_msg = "Resource not found on upstream." if status_code == 404 else "Upstream SofaScore API returned an error."
    
    return JSONResponse(
        status_code=200,
        content={
            "status": status_code,
            "error": error_msg,
        },
    )


@app.exception_handler(httpx.HTTPError)
async def _upstream_network_error(
    request: Request, exc: httpx.HTTPError
) -> JSONResponse:
    """
    Catch network-level failures (DNS, timeout, connection refused)
    and return a 200 OK response with an error payload.
    """
    logger.error("Upstream network error — %s", exc)
    return JSONResponse(
        status_code=200,
        content={
            "status": 502,
            "error": f"Unable to reach the upstream SofaScore API: {exc}",
        },
    )


# ── Health Check ────────────────────────────────────────────────────────────


@app.get(
    "/health",
    tags=["Health"],
    summary="Health check",
    description="Simple liveness probe that confirms the service is running.",
)
async def health_check() -> dict:
    """Return a simple health status payload."""
    return {"status": "healthy", "service": "sofascore-wrapper"}


# ── Include Routers ─────────────────────────────────────────────────────────

app.include_router(metadata.router)
app.include_router(matches.router)
app.include_router(players.router)
