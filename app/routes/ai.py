"""
routes/ai.py — Phase 4: AI-powered endpoints.

POST /admin/index-logs  — Generate embeddings and store in Qdrant
POST /search-similar    — Semantic search via vector similarity
POST /ask               — RAG: natural language query over logs

Prerequisites:
    - pip install qdrant-client sentence-transformers langchain langchain-community
    - Qdrant running locally on port 6333
    - Run POST /admin/index-logs once after uploading logs
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.models import LogEntry
from app.schemas import (
    SimilarLogRequest, SimilarLogResponse, SimilarLogItem,
    AskRequest, AskResponse,
)
from app.config import settings

router = APIRouter(tags=["AI"])

# Lazy-loaded singletons — initialised once, reused across requests
_embedder = None
_qdrant_client = None


def get_embedder():
    """Load sentence-transformer model (cached after first call)."""
    global _embedder
    if _embedder is None:
        try:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer(settings.embedding_model)
        except ImportError:
            raise HTTPException(
                status_code=501,
                detail=(
                    "sentence-transformers not installed. "
                    "Run: pip install sentence-transformers"
                ),
            )
    return _embedder


def get_qdrant():
    """
    Create and return a Qdrant client.
    Cached after first successful connection.
    Raises a clear 503 if Qdrant is not reachable.
    """
    global _qdrant_client
    if _qdrant_client is None:
        try:
            from qdrant_client import QdrantClient
        except ImportError:
            raise HTTPException(
                status_code=501,
                detail="qdrant-client not installed. Run: pip install qdrant-client",
            )
        try:
            client = QdrantClient(
                host=settings.qdrant_host,
                port=settings.qdrant_port,
            )
            # Verify connection is live — will raise if Qdrant is not running
            client.get_collections()
            _qdrant_client = client
        except Exception as exc:
            # Don't cache a broken client — reset so next request retries
            _qdrant_client = None
            raise HTTPException(
                status_code=503,
                detail=(
                    f"Cannot connect to Qdrant at "
                    f"{settings.qdrant_host}:{settings.qdrant_port}. "
                    f"Make sure Qdrant is running. Error: {exc}"
                ),
            )
    return _qdrant_client


# ── Index logs into Qdrant ────────────────────────────────────────────────────

@router.post("/admin/index-logs", status_code=202)
async def index_logs_to_qdrant(
    db: AsyncSession = Depends(get_db),
):
    """
    Generate embeddings for all logs and upsert into Qdrant.
    Run this once after uploading logs. Safe to re-run (idempotent).
    """
    from qdrant_client.http.models import Distance, VectorParams, PointStruct

    embedder = get_embedder()
    qdrant = get_qdrant()

    # Fetch all logs from PostgreSQL
    stmt = select(LogEntry).order_by(LogEntry.id)
    rows = (await db.execute(stmt)).scalars().all()

    if not rows:
        return {"message": "No logs found to index. Upload a log file first.", "indexed": 0}

    vector_size = embedder.get_sentence_embedding_dimension()

    # Delete old collection if it exists, then recreate fresh
    if qdrant.collection_exists(settings.qdrant_collection):
        qdrant.delete_collection(settings.qdrant_collection)

    qdrant.create_collection(
        collection_name=settings.qdrant_collection,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )

    # Generate and upsert embeddings in batches of 100
    batch_size = 100
    indexed = 0

    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        texts = [f"{row.level} {row.service}: {row.message}" for row in batch]
        vectors = embedder.encode(texts).tolist()

        points = [
            PointStruct(
                id=row.id,
                vector=vec,
                payload={
                    "log_id": row.id,
                    "level": row.level,
                    "service": row.service,
                    "message": row.message,
                    "timestamp": row.timestamp.isoformat(),
                },
            )
            for row, vec in zip(batch, vectors)
        ]

        qdrant.upsert(collection_name=settings.qdrant_collection, points=points)
        indexed += len(batch)

    return {"message": "Indexing complete.", "indexed": indexed}


# ── Semantic search ───────────────────────────────────────────────────────────

@router.post("/search-similar", response_model=SimilarLogResponse)
async def search_similar_logs(
    request: SimilarLogRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Find logs semantically similar to the given query using vector cosine similarity.
    Requires logs to be indexed first via POST /admin/index-logs.
    """
    embedder = get_embedder()
    qdrant = get_qdrant()

    # Check collection exists — friendly error if /admin/index-logs was never run
    if not qdrant.collection_exists(settings.qdrant_collection):
        raise HTTPException(
            status_code=400,
            detail=(
                "Qdrant collection not found. "
                "Run POST /admin/index-logs first to index your logs."
            ),
        )

    # Embed the query string into a vector
    query_vector = embedder.encode(request.query).tolist()

    # Version-safe search:
    #   qdrant-client >= 1.7  uses query_points(query=vector) -> QueryResponse(.points)
    #   qdrant-client <  1.7  uses search(query_vector=vector) -> list[ScoredPoint]
    if hasattr(qdrant, 'query_points'):
        response = qdrant.query_points(
            collection_name=settings.qdrant_collection,
            query=query_vector,
            limit=request.limit,
            with_payload=True,
        )
        scored_points = response.points
    else:
        scored_points = qdrant.search(
            collection_name=settings.qdrant_collection,
            query_vector=query_vector,
            limit=request.limit,
        )

    if not scored_points:
        return SimilarLogResponse(query=request.query, results=[])

    # Fetch full log rows from PostgreSQL using the IDs from Qdrant
    log_ids = [p.id for p in scored_points]
    score_map = {p.id: p.score for p in scored_points}

    stmt = select(LogEntry).where(LogEntry.id.in_(log_ids))
    rows = (await db.execute(stmt)).scalars().all()
    rows_by_id = {r.id: r for r in rows}

    # Return results in the same order Qdrant gave them (highest score first)
    similar_items = []
    for log_id in log_ids:
        row = rows_by_id.get(log_id)
        if row:
            similar_items.append(SimilarLogItem(
                id=row.id,
                timestamp=row.timestamp,
                level=row.level,
                service=row.service,
                message=row.message,
                score=round(score_map[log_id], 4),
            ))

    return SimilarLogResponse(query=request.query, results=similar_items)


# ── Ask AI (RAG) ──────────────────────────────────────────────────────────────

@router.post("/ask", response_model=AskResponse)
async def ask_about_logs(
    request: AskRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Answer a natural language question about your logs using RAG.

    Retrieves recent logs from PostgreSQL, passes them as context to a local
    LLM (Ollama), and returns a plain-English explanation.

    Requires Ollama running locally with llama3 pulled:
        ollama pull llama3
    """
    try:
        from langchain_community.llms import Ollama
    except ImportError:
        raise HTTPException(
            status_code=501,
            detail="LangChain not installed. Run: pip install langchain langchain-community",
        )

    # Pull recent logs from PostgreSQL as context for the LLM.
    # Anchor to the latest log in DB (not utcnow) so historical files always work.
    latest_stmt = select(func.max(LogEntry.timestamp))
    latest = (await db.execute(latest_stmt)).scalar_one_or_none()

    if latest is None:
        raise HTTPException(
            status_code=400,
            detail="No logs found in the database. Upload a log file first.",
        )

    cutoff = latest - timedelta(hours=request.time_window_hours)
    stmt = (
        select(LogEntry)
        .where(LogEntry.timestamp >= cutoff)
        .order_by(LogEntry.timestamp.desc())
        .limit(50)
    )
    recent_logs = (await db.execute(stmt)).scalars().all()

    if not recent_logs:
        raise HTTPException(
            status_code=400,
            detail=(
                f"No logs found within {request.time_window_hours}h of the latest log. "
                "Try increasing the time window."
            ),
        )

    log_context = "\n".join(
        f"[{r.timestamp}] {r.level} {r.service}: {r.message}"
        for r in recent_logs
    )

    # Connect to local Ollama LLM
    try:
        llm = Ollama(model="llama3")
        # Quick connectivity test
        llm.invoke("ping")
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Cannot connect to Ollama. "
                "Install from https://ollama.com, then run: ollama pull llama3. "
                f"Error: {exc}"
            ),
        )

    prompt = (
        f"You are a DevOps expert analyzing application logs.\n\n"
        f"Log context (last {request.time_window_hours} hours):\n"
        f"{log_context[:3000]}\n\n"
        f"Question: {request.question}\n\n"
        f"Give a concise technical answer. Identify root causes, "
        f"affected services, and any patterns you see."
    )

    answer = llm.invoke(prompt)

    return AskResponse(
        question=request.question,
        answer=answer,
        sources_used=len(recent_logs),
    )