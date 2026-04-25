"""
crud.py — Database operations (Create, Read, Update, Delete).
All functions are async and accept an SQLAlchemy AsyncSession.
"""

from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import select, func, and_, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LogEntry
from app.utils.log_parser import ParsedLogLine


# ── Write Operations ─────────────────────────────────────────────────────────

async def bulk_insert_logs(
    db: AsyncSession, parsed_lines: list[ParsedLogLine]
) -> dict[str, int]:
    """
    Bulk insert parsed log lines using PostgreSQL's ON CONFLICT DO NOTHING
    to silently skip duplicates (based on unique hash).

    Returns counts of inserted vs skipped rows.
    """
    if not parsed_lines:
        return {"inserted": 0, "skipped": 0}

    # Build list of dicts for bulk insert
    rows = [
        {
            "timestamp": line.timestamp,
            "level": line.level,
            "service": line.service,
            "message": line.message,
            "hash": line.hash,
        }
        for line in parsed_lines
    ]

    # pg_insert with ON CONFLICT skips duplicates without error
    stmt = pg_insert(LogEntry).values(rows).on_conflict_do_nothing(index_elements=["hash"])
    result = await db.execute(stmt)
    await db.commit()

    inserted = result.rowcount
    skipped = len(rows) - inserted

    return {"inserted": inserted, "skipped": skipped}


# ── Read Operations ──────────────────────────────────────────────────────────

async def get_logs(
    db: AsyncSession,
    level: Optional[str] = None,
    service: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[LogEntry], int]:
    """
    Fetch filtered + paginated logs.
    Returns (rows, total_count).
    """
    # Build WHERE conditions dynamically
    conditions = []
    if level:
        conditions.append(LogEntry.level == level.upper())
    if service:
        conditions.append(LogEntry.service == service)
    if start_time:
        conditions.append(LogEntry.timestamp >= start_time)
    if end_time:
        conditions.append(LogEntry.timestamp <= end_time)

    where_clause = and_(*conditions) if conditions else True

    # Count query (for pagination metadata)
    count_stmt = select(func.count()).select_from(LogEntry).where(where_clause)
    total = (await db.execute(count_stmt)).scalar_one()

    # Data query
    data_stmt = (
        select(LogEntry)
        .where(where_clause)
        .order_by(LogEntry.timestamp.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(data_stmt)).scalars().all()

    return list(rows), total


# ── Analytics Queries ────────────────────────────────────────────────────────

async def get_error_summary(
    db: AsyncSession, top_n: int = 10
) -> dict:
    """
    Group ERROR logs by (service, message), return top N by frequency.
    """
    stmt = (
        select(
            LogEntry.message,
            LogEntry.service,
            func.count().label("count"),
        )
        .where(LogEntry.level == "ERROR")
        .group_by(LogEntry.message, LogEntry.service)
        .order_by(func.count().desc())
        .limit(top_n)
    )

    rows = (await db.execute(stmt)).all()

    total_errors_stmt = select(func.count()).where(LogEntry.level == "ERROR")
    total_errors = (await db.execute(total_errors_stmt)).scalar_one()

    return {
        "total_errors": total_errors,
        "top_errors": [
            {"message": r.message, "service": r.service, "count": r.count}
            for r in rows
        ],
    }


async def get_error_trends(
    db: AsyncSession,
    hours: int = 24,
) -> list[dict]:
    """
    Group ERROR logs by hour for the last N hours.
    Anchors to the latest timestamp in the DB — not datetime.utcnow() —
    so historical log files (e.g. from last week) are always visible.
    """
    # Use the most recent log timestamp as the anchor point
    latest_stmt = select(func.max(LogEntry.timestamp))
    latest = (await db.execute(latest_stmt)).scalar_one_or_none()
    if latest is None:
        return []
    cutoff = latest - timedelta(hours=hours)

    # date_trunc('hour', timestamp) groups by hour bucket
    stmt = (
        select(
            func.date_trunc("hour", LogEntry.timestamp).label("hour"),
            func.count().label("error_count"),
        )
        .where(
            and_(
                LogEntry.level == "ERROR",
                LogEntry.timestamp >= cutoff,
            )
        )
        .group_by(text("hour"))
        .order_by(text("hour"))
    )

    rows = (await db.execute(stmt)).all()

    return [
        {"hour": r.hour.isoformat(), "error_count": r.error_count}
        for r in rows
    ]


async def get_all_hourly_errors(db: AsyncSession, hours: int = 48) -> list[dict]:
    """
    Fetch hourly error counts for anomaly detection (wider window).
    Anchors to the latest timestamp in the DB — not datetime.utcnow() —
    so historical log files are always visible.
    """
    # Use the most recent log timestamp as the anchor point
    latest_stmt = select(func.max(LogEntry.timestamp))
    latest = (await db.execute(latest_stmt)).scalar_one_or_none()
    if latest is None:
        return []
    cutoff = latest - timedelta(hours=hours)

    stmt = (
        select(
            func.date_trunc("hour", LogEntry.timestamp).label("hour"),
            func.count().label("error_count"),
        )
        .where(
            and_(
                LogEntry.level == "ERROR",
                LogEntry.timestamp >= cutoff,
            )
        )
        .group_by(text("hour"))
        .order_by(text("hour"))
    )

    rows = (await db.execute(stmt)).all()
    return [{"hour": r.hour.isoformat(), "error_count": r.error_count} for r in rows]