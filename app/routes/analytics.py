"""
routes/analytics.py — Phase 2: Log analytics (no AI).

GET /error-summary   — Top recurring errors by frequency
GET /error-trends    — Hourly error counts over time
GET /anomalies       — Spike detection via statistical thresholding
"""

import statistics
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import ErrorSummaryResponse, ErrorTrendResponse, AnomalyResponse, AnomalyItem
from app.crud import get_error_summary, get_error_trends, get_all_hourly_errors
from app.utils.cache import cache_get, cache_set, make_cache_key

router = APIRouter(tags=["Analytics"])


@router.get("/error-summary", response_model=ErrorSummaryResponse)
async def error_summary(
    top_n: int = Query(10, ge=1, le=50, description="Number of top errors to return"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return the most frequently occurring ERROR log messages.

    Groups by (service + message), sorted by occurrence count descending.
    Cached in Redis for 5 minutes.

    Example response:
        {
          "total_errors": 1500,
          "top_errors": [
            { "message": "DB timeout", "service": "PaymentService", "count": 320 }
          ]
        }
    """
    cache_key = make_cache_key("summary", top_n=top_n)
    cached = await cache_get(cache_key)
    if cached:
        return cached

    result = await get_error_summary(db, top_n=top_n)
    await cache_set(cache_key, result)

    return result


@router.get("/error-trends", response_model=ErrorTrendResponse)
async def error_trends(
    hours: int = Query(24, ge=1, le=168, description="Lookback window in hours (max 7 days)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return hourly ERROR log counts for the last N hours.

    Useful for visualizing when errors spike over time.

    Example:
        GET /error-trends?hours=48
    """
    data = await get_error_trends(db, hours=hours)
    return ErrorTrendResponse(data=data)


@router.get("/anomalies", response_model=AnomalyResponse)
async def detect_anomalies(
    hours: int = Query(48, ge=6, le=168, description="Analysis window in hours"),
    threshold_multiplier: float = Query(
        2.0, ge=1.0, le=5.0,
        description="Spike threshold = mean + (multiplier × std_dev)"
    ),
    db: AsyncSession = Depends(get_db),
):
    """
    Detect error spikes using statistical thresholding.

    Algorithm:
        1. Collect hourly ERROR counts for the window
        2. Compute mean and standard deviation
        3. Flag any hour where count > mean + (multiplier × std_dev) as a spike

    A multiplier of 2.0 flags hours that are 2 standard deviations above average.
    Lower multiplier = more sensitive; higher = less sensitive.

    Example:
        GET /anomalies?hours=48&threshold_multiplier=2.0
    """
    hourly_data = await get_all_hourly_errors(db, hours=hours)

    if len(hourly_data) < 3:
        # Not enough data points for meaningful stats
        return AnomalyResponse(
            threshold_multiplier=threshold_multiplier,
            anomalies=[]
        )

    counts = [d["error_count"] for d in hourly_data]
    mean = statistics.mean(counts)
    std_dev = statistics.stdev(counts) if len(counts) > 1 else 0.0
    threshold = mean + (threshold_multiplier * std_dev)

    anomalies = []
    for item in hourly_data:
        count = item["error_count"]
        deviation = (count - mean) / std_dev if std_dev > 0 else 0.0
        is_spike = count > threshold

        anomalies.append(AnomalyItem(
            hour=item["hour"],
            error_count=count,
            average=round(mean, 2),
            deviation=round(deviation, 2),
            is_spike=is_spike,
        ))

    return AnomalyResponse(
        threshold_multiplier=threshold_multiplier,
        anomalies=anomalies,
    )
