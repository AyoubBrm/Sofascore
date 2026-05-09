`# API Overview

A comprehensive Sports Data API for retrieving real-time matches, historical data, player profiles, statistics, odds, and detailed event metadata for various sports.

## 🎯 API Overview

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/sports` | GET | Get all supported sports |
| `/api/categories` | GET | Get all categories/regions |
| `/api/categories/{id}/tournaments`| GET | Get tournaments for a category |
| `/api/live-matches` | GET | Get all live matches |
| `/api/matches/by-date` | GET | Get matches scheduled on a date |
| `/api/matches/{id}/details` | GET | Get full match details |
| `/api/matches/{id}/statistics` | GET | Get match statistics |
| `/api/matches/{id}/lineups` | GET | Get match starting lineups and substitutes |
| `/api/matches/{id}/incidents` | GET | Get match events (goals, cards, etc.) |
| `/api/matches/{id}/odds` | GET | Get match betting odds |
| `/api/matches/{id}/point-by-point`| GET | Get granular point-by-point scoring |
| `/api/matches/{id}/votes` | GET | Get fan voting results |
| `/api/matches/{id}/comments` | GET | Get editorial or user comments |
| `/api/players/{id}/details` | GET | Get full player profile |
| `/api/players/{id}/transfer-history`| GET | Get player's transfer history |

## 🚀 Core Endpoints

### 1. Live Matches
**GET** `/api/live-matches?sport_slug={SPORT}`

Retrieve all matches currently in progress.

**Parameters:**
- `sport_slug` (optional): Sport slug to filter (default: `football`, e.g., `football`, `basketball`, `tennis`)

**Example:**
```bash
curl "https://YOUR-API-HOST.p.rapidapi.com/api/live-matches?sport_slug=football" \
  --header 'x-rapidapi-host: YOUR-API-HOST.p.rapidapi.com' \
  --header 'x-rapidapi-key: YOUR_KEY'
```

---

### 2. Matches by Date
**GET** `/api/matches/by-date?date={DATE}&sport_slug={SPORT}`

Retrieve all matches scheduled for a specific calendar date.

**Parameters:**
- `date` (required): ISO-8601 date string (e.g., `2025-06-15`)
- `sport_slug` (optional): Sport slug to filter (default: `football`)

**Example:**
```bash
curl "https://YOUR-API-HOST.p.rapidapi.com/api/matches/by-date?date=2025-06-15&sport_slug=football" \
  --header 'x-rapidapi-host: YOUR-API-HOST.p.rapidapi.com' \
  --header 'x-rapidapi-key: YOUR_KEY'
```

---

## 📊 Match Details & Sub-resources

### 3. Match Details
**GET** `/api/matches/{match_id}/details`

Retrieve extended details for a single match, including venue, referee, and form.

**Parameters:**
- `match_id` (required): Numeric match ID

**Example:**
```bash
curl "https://YOUR-API-HOST.p.rapidapi.com/api/matches/123456/details" \
  --header 'x-rapidapi-host: YOUR-API-HOST.p.rapidapi.com' \
  --header 'x-rapidapi-key: YOUR_KEY'
```

---

### 4. Match Statistics
**GET** `/api/matches/{match_id}/statistics`

Retrieve aggregated match statistics like possession, shots, and passes.

**Parameters:**
- `match_id` (required): Numeric match ID

---

### 5. Match Lineups
**GET** `/api/matches/{match_id}/lineups`

Fetch starting XI, substitutes, and formations for both teams.

**Parameters:**
- `match_id` (required): Numeric match ID

---

### 6. Match Incidents
**GET** `/api/matches/{match_id}/incidents`

Retrieve in-match incidents such as goals, cards, and substitutions.

**Parameters:**
- `match_id` (required): Numeric match ID

---

### 7. Match Odds
**GET** `/api/matches/{match_id}/odds`

Retrieve pre-match and live betting odds from various bookmakers.

**Parameters:**
- `match_id` (required): Numeric match ID

---

## 🧍 Player Endpoints

### 8. Player Details
**GET** `/api/players/{player_id}/details`

Fetch full profile data for a single player including height, position, team, and nationality.

**Parameters:**
- `player_id` (required): Numeric player ID

**Example:**
```bash
curl "https://YOUR-API-HOST.p.rapidapi.com/api/players/98765/details" \
  --header 'x-rapidapi-host: YOUR-API-HOST.p.rapidapi.com' \
  --header 'x-rapidapi-key: YOUR_KEY'
```

---

### 9. Player Transfer History
**GET** `/api/players/{player_id}/transfer-history`

Retrieve the chronological list of transfers for a player, including transfer fees and source/destination clubs.

**Parameters:**
- `player_id` (required): Numeric player ID

---

## 📚 Metadata Endpoints

### 10. Sports & Categories
Get information about supported sports, regions, and competitions.

- **GET** `/api/sports` - Get all sports.
- **GET** `/api/categories?sport={SPORT}&slug={SLUG}` - Get all categories.
- **GET** `/api/categories/{category_id}/tournaments` - Get tournaments for a specific category.

**Example:**
```bash
curl "https://YOUR-API-HOST.p.rapidapi.com/api/sports" \
  --header 'x-rapidapi-host: YOUR-API-HOST.p.rapidapi.com' \
  --header 'x-rapidapi-key: YOUR_KEY'
```

---

## ⚠️ Error Handling

| Status Code | Description |
|-------------|-------------|
| 200 | Success |
| 400 | Bad Request (e.g., Invalid parameters or missing required fields) |
| 404 | Resource not found (e.g., invalid match ID) |
| 500 | Server error |

**Example error response:**
```json
{
  "detail": "Match not found or data unavailable."
}
```
`