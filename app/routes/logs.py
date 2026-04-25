"""
routes/logs.py — Phase 1: Log upload + query endpoints.

POST /upload-log  — Upload a .log file, parse, and store
GET  /logs        — Query logs with filters and pagination
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import UploadResponse, LogListResponse, LogEntryResponse
from app.crud import bulk_insert_logs, get_logs
from app.utils.log_parser import parse_log_file
from app.utils.cache import cache_get, cache_set, cache_delete_pattern, make_cache_key

router = APIRouter(tags=["Logs"])

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB limit


@router.post("/upload-log", response_model=UploadResponse, status_code=201)
async def upload_log_file(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a .log file for ingestion.

    - Only .log files are accepted
    - Lines are parsed using regex (invalid lines are skipped gracefully)
    - Duplicates are silently skipped via hash deduplication
    - Uses bulk insert for performance
    """
    # ── Validation ──────────────────────────────────────────────────
    if not file.filename or not file.filename.endswith(".log"):
        raise HTTPException(
            status_code=400,
            detail="Only .log files are accepted. Please upload a valid log file.",
        )

    content_bytes = await file.read()

    if len(content_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(content_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024*1024)}MB.",
        )

    # ── Parse ────────────────────────────────────────────────────────
    try:
        content = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400, detail="File must be UTF-8 encoded text."
        )

    parsed_lines, total_lines, parse_errors = parse_log_file(content)

    if not parsed_lines:
        raise HTTPException(
            status_code=422,
            detail="No valid log lines found in file. Check the expected format.",
        )

    # ── Store ────────────────────────────────────────────────────────
    result = await bulk_insert_logs(db, parsed_lines)

    # Invalidate cached log queries since new data was inserted
    await cache_delete_pattern("logs:*")
    await cache_delete_pattern("summary:*")

    return UploadResponse(
        filename=file.filename,
        total_lines=total_lines,
        parsed=len(parsed_lines),
        inserted=result["inserted"],
        skipped=result["skipped"],
        errors=parse_errors,
    )


@router.get("/logs", response_model=LogListResponse)
async def query_logs(
    level: Optional[str] = Query(None, description="Filter by level: INFO, ERROR, WARNING"),
    service: Optional[str] = Query(None, description="Filter by service name"),
    start_time: Optional[datetime] = Query(None, description="ISO datetime start filter"),
    end_time: Optional[datetime] = Query(None, description="ISO datetime end filter"),
    limit: int = Query(50, ge=1, le=500, description="Max rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip (for pagination)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Query logs with optional filters and pagination.

    Responses are cached in Redis (TTL: 5 minutes).
    Cache is automatically invalidated on new log uploads.

    Example:
        GET /logs?level=ERROR&service=PaymentService&limit=20&offset=0
    """
    # ── Cache Check ──────────────────────────────────────────────────
    cache_key = make_cache_key(
        "logs",
        level=level,
        service=service,
        start_time=str(start_time),
        end_time=str(end_time),
        limit=limit,
        offset=offset,
    )

    cached = await cache_get(cache_key)
    if cached:
        return cached  # FastAPI will validate against LogListResponse

    # ── Database Query ───────────────────────────────────────────────
    rows, total = await get_logs(
        db,
        level=level,
        service=service,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        offset=offset,
    )

    response = LogListResponse(
        total=total,
        limit=limit,
        offset=offset,
        data=[LogEntryResponse.model_validate(r) for r in rows],
    )

    # ── Cache Store ──────────────────────────────────────────────────
    await cache_set(cache_key, response.model_dump())

    return response
