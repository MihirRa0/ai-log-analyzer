# AI Log Analyzer

A backend system for ingesting, storing, querying, and analyzing application logs — built with FastAPI, PostgreSQL, and Redis, with optional AI features powered by local embeddings and Qdrant.

Designed as a **portfolio-grade backend project** for developers learning clean architecture, async Python, and AI integration.

---

## Architecture Overview

```
┌────────────────────────────────────────────────┐
│                   FastAPI App                  │
│  ┌──────────┐  ┌────────────┐  ┌───────────┐  │
│  │ /logs    │  │ /analytics │  │ /ai       │  │
│  └────┬─────┘  └─────┬──────┘  └─────┬─────┘  │
│       │              │               │         │
│  ┌────▼──────────────▼───┐   ┌───────▼──────┐  │
│  │     PostgreSQL        │   │   Qdrant     │  │
│  │   (SQLAlchemy ORM)    │   │ (Vectors)    │  │
│  └───────────────────────┘   └──────────────┘  │
│  ┌──────────────────────┐                       │
│  │   Redis (Cache)      │                       │
│  └──────────────────────┘                       │
└────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer       | Technology                        |
|-------------|-----------------------------------|
| API         | FastAPI + Uvicorn                 |
| ORM         | SQLAlchemy (async) + asyncpg      |
| Migrations  | Alembic                           |
| Database    | PostgreSQL                        |
| Caching     | Redis                             |
| Embeddings  | sentence-transformers (local)     |
| Vector DB   | Qdrant (local)                    |
| RAG         | LangChain + Ollama (local LLM)    |

---

## Project Structure

```
ai-log-analyzer/
├── app/
│   ├── main.py          # FastAPI app, lifespan, route registration
│   ├── config.py        # Settings via pydantic-settings + .env
│   ├── database.py      # Async SQLAlchemy engine + session
│   ├── models.py        # ORM models (LogEntry)
│   ├── schemas.py       # Pydantic request/response schemas
│   ├── crud.py          # All DB operations
│   ├── utils/
│   │   ├── log_parser.py  # Regex log parser
│   │   └── cache.py       # Redis helpers
│   └── routes/
│       ├── logs.py        # Phase 1: upload + query
│       ├── analytics.py   # Phase 2: summaries + anomaly detection
│       └── ai.py          # Phase 4: semantic search + RAG
├── alembic/
│   └── env.py
├── alembic.ini
├── sample_data/
│   └── sample.log
├── requirements.txt
├── .env
└── README.md
```

---

## Local Setup

### Prerequisites

- Python 3.11+
- PostgreSQL 14+ running locally
- Redis running locally

### 1. Clone & create virtualenv

```bash
git clone <repo>
cd ai-log-analyzer
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 2. Install dependencies

```bash
# Core backend (Phases 1–3)
pip install fastapi uvicorn[standard] python-multipart sqlalchemy asyncpg \
            alembic psycopg2-binary redis pydantic pydantic-settings python-dotenv httpx

# AI features (Phase 4 only — skip if not needed)
pip install langchain langchain-community qdrant-client sentence-transformers
```

Or install everything at once:
```bash
pip install -r requirements.txt
```

### 3. Configure environment

Edit `.env` with your local PostgreSQL credentials:

```env
DATABASE_URL=postgresql+asyncpg://postgres:yourpassword@localhost:5432/log_analyzer
SYNC_DATABASE_URL=postgresql://postgres:yourpassword@localhost:5432/log_analyzer
REDIS_URL=redis://localhost:6379
```

### 4. Create the database

```bash
psql -U postgres -c "CREATE DATABASE log_analyzer;"
```

### 5. Run migrations (or let app auto-create tables)

```bash
# Option A: Alembic (recommended)
alembic revision --autogenerate -m "initial"
alembic upgrade head

# Option B: Auto-create on startup (dev only)
# Tables are created automatically when the app starts
```

### 6. Start Redis

```bash
# macOS
brew services start redis

# Ubuntu/Debian
sudo systemctl start redis

# Or run directly
redis-server
```

### 7. Run the application

```bash
uvicorn app.main:app --reload --port 8000
```

Visit **http://localhost:8000/docs** for interactive API documentation.

---

## API Reference

### Phase 1 — Log Management

#### Upload a log file
```bash
curl -X POST http://localhost:8000/upload-log \
  -F "file=@sample_data/sample.log"
```

Response:
```json
{
  "filename": "sample.log",
  "total_lines": 95,
  "parsed": 92,
  "inserted": 92,
  "skipped": 0,
  "errors": 3
}
```

#### Query logs with filters
```bash
# All ERROR logs
curl "http://localhost:8000/logs?level=ERROR"

# PaymentService errors in a time range
curl "http://localhost:8000/logs?level=ERROR&service=PaymentService&limit=20&offset=0"

# With time range
curl "http://localhost:8000/logs?start_time=2026-04-01T08:00:00&end_time=2026-04-01T10:00:00"
```

---

### Phase 2 — Analytics

#### Top recurring errors
```bash
curl "http://localhost:8000/error-summary?top_n=5"
```

#### Hourly error trends
```bash
curl "http://localhost:8000/error-trends?hours=24"
```

#### Anomaly detection
```bash
# Flag hours with errors > 2 standard deviations above mean
curl "http://localhost:8000/anomalies?hours=48&threshold_multiplier=2.0"
```

---

### Phase 4 — AI Features (requires Qdrant + Ollama)

#### Setup Qdrant locally
```bash
# Download from https://qdrant.tech/documentation/guides/installation/
./qdrant
# Runs at http://localhost:6333
```

#### Setup Ollama (local LLM)
```bash
# Install from https://ollama.com
ollama pull llama3
```

#### Index logs into Qdrant
```bash
curl -X POST http://localhost:8000/admin/index-logs
```

#### Semantic search
```bash
curl -X POST http://localhost:8000/search-similar \
  -H "Content-Type: application/json" \
  -d '{"query": "database connection refused", "limit": 5}'
```

#### Ask questions about logs
```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Why did the payment service fail?", "time_window_hours": 24}'
```

---

## Log File Format

```
YYYY-MM-DD HH:MM:SS LEVEL ServiceName Message text here
```

Supported levels: `INFO`, `WARNING`, `ERROR`, `DEBUG`, `CRITICAL`

Example:
```
2026-04-01 08:01:30 ERROR PaymentService Database connection timeout after 30s
2026-04-01 08:03:00 INFO AuthService Token refresh successful: user_id=1042
2026-04-01 09:00:15 WARNING AuthService Unusual login pattern detected
```

Lines that don't match the format are skipped gracefully.

---

## How Redis Caching Works

```
Request → Check Redis → HIT  → Return cached response
                      → MISS → Query PostgreSQL
                                → Store in Redis (TTL=5min)
                                → Return response
```

Cache is automatically invalidated when new logs are uploaded.

Cache key format: `logs:<md5_of_filters>` or `summary:<md5_of_params>`

---

## How Anomaly Detection Works

1. Collect hourly ERROR counts over the analysis window
2. Compute `mean` and `std_dev` of counts
3. Threshold = `mean + (multiplier × std_dev)`
4. Any hour exceeding the threshold is flagged as a spike

| Multiplier | Sensitivity |
|------------|-------------|
| 1.0        | Very sensitive (flags mild spikes) |
| 2.0        | Balanced (default) |
| 3.0        | Only major spikes |

---

## Development Notes

- All DB operations are **async** (asyncpg driver)
- Bulk inserts use PostgreSQL's `ON CONFLICT DO NOTHING` for deduplication
- Indexes on `timestamp`, `level`, and `(service, level)` for fast filtering
- Redis errors never break API responses (fail-silent pattern)
- AI routes fail gracefully with clear error messages if dependencies are missing

---

## Running Tests

```bash
pip install pytest pytest-asyncio httpx

# Run all tests
pytest tests/ -v

# Test log parser specifically
python -m pytest tests/test_parser.py -v
```
