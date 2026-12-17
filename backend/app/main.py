
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.api.v1.auth import router as auth_router
from app.api.v1.categories import router as categories_router
from app.api.v1.statistics import router as statistics_router
from app.api.v1.transactions import router as transactions_router
from app.core.config import get_settings
from app.core.middleware import RequestContextMiddleware, setup_logging
from app.core.rate_limit import build_rate_limiter, close_rate_limiters
from app.db.indexes import create_indexes
from app.db.mongo import (
    close_mongo_connection,
    connect_to_mongo,
)
from app.db.ownership import require_ownership_ready
from app.db.seed import seed_categories


settings = get_settings()
api_limit = build_rate_limiter(settings.rate_limit_requests, settings.rate_limit_period_seconds, "api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    await connect_to_mongo(app)

    try:
        database = app.state.mongo_db
        await require_ownership_ready(database)
        await create_indexes(database)
        await seed_categories(database)

        yield
    finally:
        try:
            await close_rate_limiters()
        finally:
            await close_mongo_connection(app)


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)


app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["Retry-After", "X-Request-ID"],
)


for router in (auth_router, categories_router, transactions_router, statistics_router):
    app.include_router(router, prefix=settings.api_v1_prefix, dependencies=[Depends(api_limit)])


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    safe_errors = [{key: item[key] for key in ("type", "loc", "msg")} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(safe_errors)})


@app.get("/health")
async def health(request: Request):
    try:
        database = getattr(request.app.state, "mongo_db", None)
        if database is None:
            raise RuntimeError("MongoDB connection is not initialized")
        await database.command("ping")
        return {"status": "ok", "database": "connected"}
    except (RuntimeError, PyMongoError):
        raise HTTPException(
            status_code=503,
            detail={
                "code": "DATABASE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )


@app.get(f"{settings.api_v1_prefix}/health")
async def api_health(request: Request):
    return await health(request)
