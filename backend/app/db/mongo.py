from fastapi import FastAPI, Request
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings


async def connect_to_mongo(app: FastAPI) -> None:
    settings = get_settings()
    mongo_client = AsyncMongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=settings.mongo_server_selection_timeout_ms,
        minPoolSize=settings.mongo_min_pool_size,
        maxPoolSize=settings.mongo_max_pool_size,
        tz_aware=True,
    )

    try:
        await mongo_client.admin.command("ping")
    except Exception:
        await mongo_client.close()
        raise

    app.state.mongo_client = mongo_client
    app.state.mongo_db = mongo_client[settings.mongodb_database]


async def close_mongo_connection(app: FastAPI) -> None:
    client = getattr(app.state, "mongo_client", None)
    if client is not None:
        await client.close()

    app.state.mongo_client = None
    app.state.mongo_db = None


def get_database(request: Request) -> AsyncDatabase:
    database = getattr(request.app.state, "mongo_db", None)
    if database is None:
        raise RuntimeError("MongoDB connection is not initialized")

    return database
