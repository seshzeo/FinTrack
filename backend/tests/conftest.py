import os
from uuid import uuid4

TEST_DATABASE = f"fintrack_test_{uuid4().hex}"
os.environ.update(
    APP_ENV="test",
    MONGODB_URI=os.getenv("FINTRACK_TEST_MONGODB_URI", "mongodb://127.0.0.1:27017"),
    MONGODB_DATABASE=TEST_DATABASE,
    API_V1_PREFIX="/api/v1",
    CORS_ORIGINS='["http://localhost:5173"]',
    JWT_SECRET_KEY="isolated-fintrack-test-secret-0123456789abcdef",
    JWT_ALGORITHM="HS256",
    REDIS_URL="",
    RATE_LIMIT_REQUESTS="100000",
    AUTH_RATE_LIMIT_REQUESTS="100000",
)

import pytest_asyncio
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.main import app

TEST_PASSWORD = "TestPass123"


@pytest_asyncio.fixture(scope="session")
async def database():
    if get_settings().mongodb_database != TEST_DATABASE:
        raise RuntimeError("Тесты требуют отдельную тестовую БД")
    async with LifespanManager(app):
        db = app.state.mongo_db
        try:
            yield db
        finally:
            await db.client.drop_database(TEST_DATABASE)


@pytest_asyncio.fixture
async def bare_client(database):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def make_user(bare_client):
    async def create():
        email = f"test-{uuid4().hex}@example.com"
        response = await bare_client.post(
            "/api/v1/auth/register", json={"email": email, "password": TEST_PASSWORD}
        )
        assert response.status_code == 201, response.text
        tokens = response.json()
        return email, tokens, {"Authorization": f"Bearer {tokens['access_token']}"}
    return create


@pytest_asyncio.fixture
async def client(bare_client, make_user):
    _, _, headers = await make_user()
    bare_client.headers.update(headers)
    return bare_client
