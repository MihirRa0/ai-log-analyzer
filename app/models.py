"""
models.py — SQLAlchemy ORM models.
Defines the 'logs' table with proper indexing.
"""

from datetime import datetime
from sqlalchemy import (
    Integer, String, Text, DateTime, Index,
    func
)
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class LogEntry(Base):
    """
    Represents a single parsed log line.
    Hash field enables deduplication across uploads.
    """
    __tablename__ = "logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # Core parsed fields
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)   # INFO, ERROR, WARNING
    service: Mapped[str] = mapped_column(String(100), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    # Deduplication — SHA256 hash of (timestamp + level + service + message)
    hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)

    # Record creation time (not the log time)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # ── Indexes ────────────────────────────────────────────────────────────
    # Composite indexes for common query patterns
    __table_args__ = (
        Index("ix_logs_timestamp", "timestamp"),
        Index("ix_logs_level", "level"),
        Index("ix_logs_service_level", "service", "level"),
    )

    def __repr__(self) -> str:
        return f"<LogEntry {self.id} [{self.level}] {self.service}: {self.message[:50]}>"
