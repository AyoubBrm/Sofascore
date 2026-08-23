# SofaScore FastAPI Wrapper

A high-performance FastAPI proxy for the **SofaScore Live Sports API** with
async HTTP client, Pydantic validation, optional proxy support, and Docker
infrastructure.

## Quick Start

```bash
# 1. Create your .env from the template
cp .env.example .env

# 2. Build and start all services
docker compose up --build -d

# 3. Open the Swagger docs
open http://localhost:8000/docs
```

## Architecture

```
app/
├── main.py              # FastAPI app, lifespan, global exception handlers
├── config.py            # pydantic-settings configuration
├── database.py          # SQLAlchemy async engine (placeholder)
├── models/
│   └── schemas.py       # Pydantic response schemas
├── services/
│   └── sofascore.py     # SofaScoreService (httpx.AsyncClient)
└── routes/
    ├── metadata.py      # /categories, /sports, /tournaments
    ├── matches.py       # /live-matches, /matches/*
    └── players.py       # /players/*
```

## Services (Docker Compose)

| Service   | Port  | Description                    |
| --------- | ----- | ------------------------------ |
| `api`     | 8000  | FastAPI application            |
| `db`      | 5441  | PostgreSQL 15                  |
| `adminer` | 8081  | Database management UI         |

## API Endpoints

### Metadata
- `GET /api/categories` — All categories
- `GET /api/sports` — All sports
- `GET /api/categories/{id}/tournaments` — Category tournaments

### Matches
- `GET /api/live-matches` — Live matches
- `GET /api/matches/by-date?date=YYYY-MM-DD` — Matches by date
- `GET /api/matches/{id}/comments` — Match comments
- `GET /api/matches/{id}/details` — Match details
- `GET /api/matches/{id}/incidents` — Match incidents
- `GET /api/matches/{id}/lineups` — Match lineups
- `GET /api/matches/{id}/odds` — Match odds
- `GET /api/matches/{id}/point-by-point` — Point by point
- `GET /api/matches/{id}/statistics` — Match statistics
- `GET /api/matches/{id}/votes` — Match votes

### Players
- `GET /api/players/{id}/details` — Player details
- `GET /api/players/{id}/transfer-history` — Transfer history

### Health
- `GET /health` — Liveness probe

## Proxy Support

Set `HTTP_PROXY` in your `.env` to route all upstream requests through a proxy:

```env
HTTP_PROXY=http://user:pass@proxy.example.com:8080
```

If `HTTP_PROXY` is empty or unset, upstream requests are made directly. The
service deliberately ignores ambient `HTTP_PROXY`, `HTTPS_PROXY`, and
`ALL_PROXY` variables unless `HTTP_PROXY` is explicitly configured, preventing
unexpected proxy authentication failures in container and CI environments.

Leave it empty for direct connections.

## Environment Variables

| Variable              | Default                       | Description              |
| --------------------- | ----------------------------- | ------------------------ |
| `SOFASCORE_BASE_URL`  | `https://api.sofascore.com`   | Upstream API base URL    |
| `HTTP_PROXY`          | *(empty)*                     | Optional HTTP proxy      |
| `POSTGRES_DB`         | `sofascore_db`                | Database name            |
| `POSTGRES_USER`       | `sofascore_usr`               | Database user            |
| `POSTGRES_PASSWORD`   | `changeme`                    | Database password        |
| `DEBUG`               | `1`                           | Enable debug logging     |
