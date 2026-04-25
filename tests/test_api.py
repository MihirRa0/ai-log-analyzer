"""
tests/test_api.py — Integration tests for FastAPI endpoints.
Uses httpx AsyncClient + in-memory SQLite for isolation.

Run with: pytest tests/test_api.py -v
"""

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from app.main import app
from app.database import get_db, Base


# ── Test Database Setup ──────────────────────────────────────────────────────

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DB_URL, echo=False)
TestSessionLocal = async_sessionmaker(
    bind=test_engine, class_=AsyncSession, expire_on_commit=False
)


async def override_get_db():
    async with TestSessionLocal() as session:
        yield session


@pytest_asyncio.fixture(autouse=True)
async def setup_test_db():
    """Create tables before each test, drop after."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app.dependency_overrides[get_db] = override_get_db
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ── Helper ───────────────────────────────────────────────────────────────────

SAMPLE_LOG_CONTENT = b"""2026-04-01 08:00:01 INFO AuthService User login successful
2026-04-01 08:01:30 ERROR PaymentService Database connection timeout
2026-04-01 08:02:00 WARNING OrderService Inventory low
2026-04-01 08:03:00 ERROR PaymentService Database connection timeout
2026-04-01 09:00:00 ERROR DatabaseService Connection pool exhausted
"""


async def upload_sample(client: AsyncClient) -> dict:
    response = await client.post(
        "/upload-log",
        files={"file": ("test.log", SAMPLE_LOG_CONTENT, "text/plain")},
    )
    return response.json()


# ── Upload Tests ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_valid_log(client):
    response = await client.post(
        "/upload-log",
        files={"file": ("test.log", SAMPLE_LOG_CONTENT, "text/plain")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["parsed"] == 5
    assert data["inserted"] == 5
    assert data["skipped"] == 0


@pytest.mark.asyncio
async def test_upload_rejects_non_log_file(client):
    response = await client.post(
        "/upload-log",
        files={"file": ("test.txt", b"some content", "text/plain")},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_upload_empty_file(client):
    response = await client.post(
        "/upload-log",
        files={"file": ("empty.log", b"", "text/plain")},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_upload_deduplication(client):
    # Upload same file twice — second upload should have 0 inserts
    await upload_sample(client)
    response = await client.post(
        "/upload-log",
        files={"file": ("test.log", SAMPLE_LOG_CONTENT, "text/plain")},
    )
    data = response.json()
    assert data["inserted"] == 0
    assert data["skipped"] == 5


# ── Query Tests ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_logs_all(client):
    await upload_sample(client)
    response = await client.get("/logs")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 5
    assert len(data["data"]) == 5


@pytest.mark.asyncio
async def test_get_logs_filter_by_level(client):
    await upload_sample(client)
    response = await client.get("/logs?level=ERROR")
    data = response.json()
    assert data["total"] == 3
    assert all(d["level"] == "ERROR" for d in data["data"])


@pytest.mark.asyncio
async def test_get_logs_filter_by_service(client):
    await upload_sample(client)
    response = await client.get("/logs?service=PaymentService")
    data = response.json()
    assert data["total"] == 2


@pytest.mark.asyncio
async def test_get_logs_pagination(client):
    await upload_sample(client)
    response = await client.get("/logs?limit=2&offset=0")
    data = response.json()
    assert len(data["data"]) == 2
    assert data["total"] == 5  # total still reflects full count


# ── Analytics Tests ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_error_summary(client):
    await upload_sample(client)
    response = await client.get("/error-summary")
    assert response.status_code == 200
    data = response.json()
    assert data["total_errors"] == 3
    assert len(data["top_errors"]) > 0


@pytest.mark.asyncio
async def test_error_trends(client):
    await upload_sample(client)
    response = await client.get("/error-trends?hours=24")
    assert response.status_code == 200
    data = response.json()
    assert "data" in data


# ── Health Check ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
