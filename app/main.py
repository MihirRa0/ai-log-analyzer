# """
# main.py — FastAPI application entry point.

# Run with:
#     uvicorn app.main:app --reload --port 8000

# API docs available at:
#     http://localhost:8000/docs   (Swagger UI)
#     http://localhost:8000/redoc  (ReDoc)
# """

# from contextlib import asynccontextmanager

# from fastapi import FastAPI
# from fastapi.middleware.cors import CORSMiddleware

# from app.database import create_tables
# from app.utils.cache import close_redis
# from app.routes import logs, analytics, ai


# # ── Lifespan: startup + shutdown events ──────────────────────────────────────

# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     """
#     Run setup before app starts and cleanup before it stops.
#     """
#     # Startup
#     print("🚀 Starting AI Log Analyzer...")
#     await create_tables()  # create DB tables if not exist (dev mode)
#     print("✅ Database tables ready")
#     print("✅ Startup complete — API is live")

#     yield  # application runs here

#     # Shutdown
#     print("🛑 Shutting down...")
#     await close_redis()
#     print("✅ Redis connection closed")


# # ── App Instance ──────────────────────────────────────────────────────────────

# app = FastAPI(
#     title="AI Log Analyzer",
#     description="""
# A backend system for ingesting, storing, querying, and analyzing application logs.

# ## Phases
# - **Phase 1**: Log upload and query (PostgreSQL + FastAPI)
# - **Phase 2**: Analytics — error summaries, trends, anomaly detection
# - **Phase 3**: Redis caching layer
# - **Phase 4**: AI — semantic search + RAG (Qdrant + LangChain)

# ## Quick Start
# 1. Upload a log file: `POST /upload-log`
# 2. Query logs: `GET /logs?level=ERROR`
# 3. View error summary: `GET /error-summary`
#     """,
#     version="1.0.0",
#     lifespan=lifespan,
# )

# # Allow all origins in dev (restrict in production)
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_methods=["*"],
#     allow_headers=["*"],
# )


# # ── Route Registration ────────────────────────────────────────────────────────

# app.include_router(logs.router)          # Phase 1: /upload-log, /logs
# app.include_router(analytics.router)    # Phase 2: /error-summary, /error-trends, /anomalies
# app.include_router(ai.router)           # Phase 4: /search-similar, /ask


# # ── Health Check ──────────────────────────────────────────────────────────────

# @app.get("/health", tags=["System"])
# async def health_check():
#     """Simple health check endpoint."""
#     return {"status": "ok", "service": "ai-log-analyzer"}


# @app.get("/", tags=["System"])
# async def root():
#     """Redirect hint to API docs."""
#     return {
#         "message": "AI Log Analyzer is running.",
#         "docs": "/docs",
#         "health": "/health",
#     }



"""
main.py — FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload --port 8000

Frontend dashboard:
    http://localhost:8000/

API docs:
    http://localhost:8000/docs
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import create_tables
from app.utils.cache import close_redis
from app.routes import logs, analytics, ai


# ── Lifespan: startup + shutdown events ──────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run setup before app starts, cleanup before it stops."""
    print("🚀 Starting AI Log Analyzer...")
    await create_tables()
    print("✅ Database tables ready")
    print("✅ Startup complete — visit http://localhost:8000")
    yield
    print("🛑 Shutting down...")
    await close_redis()
    print("✅ Redis connection closed")


# ── App Instance ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Log Analyzer",
    description="""
A backend system for ingesting, storing, querying, and analyzing application logs.

## Phases
- **Phase 1**: Log upload and query (PostgreSQL + FastAPI)
- **Phase 2**: Analytics — error summaries, trends, anomaly detection
- **Phase 3**: Redis caching layer
- **Phase 4**: AI — semantic search + RAG (Qdrant + LangChain)
    """,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Static files (frontend) ───────────────────────────────────────────────────

STATIC_DIR = Path(__file__).parent.parent / "static"

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── Route Registration ────────────────────────────────────────────────────────

app.include_router(logs.router)       # Phase 1: /upload-log, /logs
app.include_router(analytics.router)  # Phase 2: /error-summary, /error-trends, /anomalies
app.include_router(ai.router)         # Phase 4: /search-similar, /ask


# ── Frontend + Health ─────────────────────────────────────────────────────────

@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint — used by the frontend to verify API is up."""
    return {"status": "ok", "service": "ai-log-analyzer"}


@app.get("/", tags=["System"], include_in_schema=False)
async def frontend():
    """Serve the frontend dashboard."""
    index = Path(__file__).parent.parent / "static" / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {
        "message": "Frontend not found. Place index.html in the static/ folder.",
        "docs": "/docs",
    }
