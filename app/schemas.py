"""
schemas.py — Pydantic schemas for request/response validation.
Keeps API contracts explicit and documented.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Log Response ────────────────────────────────────────────────────────────

class LogEntryResponse(BaseModel):
    """Single log entry returned by the API."""
    id: int
    timestamp: datetime
    level: str
    service: str
    message: str
    hash: str
    created_at: datetime

    model_config = {"from_attributes": True}  # allows .from_orm()


class LogListResponse(BaseModel):
    """Paginated list of log entries."""
    total: int
    limit: int
    offset: int
    data: list[LogEntryResponse]


# ── Upload Response ──────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    """Response after log file upload."""
    filename: str
    total_lines: int
    parsed: int       # successfully parsed
    inserted: int     # new (non-duplicate) rows inserted
    skipped: int      # duplicates skipped
    errors: int       # lines that couldn't be parsed


# ── Analytics ───────────────────────────────────────────────────────────────

class ErrorSummaryItem(BaseModel):
    """One entry in the error frequency summary."""
    message: str
    service: str
    count: int


class ErrorSummaryResponse(BaseModel):
    """Top recurring errors."""
    total_errors: int
    top_errors: list[ErrorSummaryItem]


class ErrorTrendItem(BaseModel):
    """Error count for a single hour bucket."""
    hour: str         # ISO format: "2026-02-20T14:00:00"
    error_count: int


class ErrorTrendResponse(BaseModel):
    """Hourly error trend over a time window."""
    data: list[ErrorTrendItem]


class AnomalyItem(BaseModel):
    """A detected spike in error volume."""
    hour: str
    error_count: int
    average: float
    deviation: float
    is_spike: bool


class AnomalyResponse(BaseModel):
    """Anomaly detection result."""
    threshold_multiplier: float
    anomalies: list[AnomalyItem]


# ── AI Phase Schemas (Phase 4) ───────────────────────────────────────────────

class SimilarLogRequest(BaseModel):
    """Request body for semantic search."""
    query: str = Field(..., min_length=3, description="Log message or search query")
    limit: int = Field(default=5, ge=1, le=20)


class SimilarLogItem(BaseModel):
    """A log entry with similarity score."""
    id: int
    timestamp: datetime
    level: str
    service: str
    message: str
    score: float


class SimilarLogResponse(BaseModel):
    """Semantic search results."""
    query: str
    results: list[SimilarLogItem]


class AskRequest(BaseModel):
    """RAG query request."""
    question: str = Field(..., min_length=5, description="Natural language question about logs")
    time_window_hours: int = Field(default=24, ge=1, le=168)


class AskResponse(BaseModel):
    """RAG-generated answer with source logs."""
    question: str
    answer: str
    sources_used: int
