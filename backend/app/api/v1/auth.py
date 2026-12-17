from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Response
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from app.core.auth import (
    DUMMY_HASH, create_access_token, create_refresh_token, decode_token,
    get_current_user, hash_password, unauthorized, verify_password,
)
from app.core.config import get_settings
from app.core.rate_limit import build_rate_limiter
from app.db.mongo import get_database
from app.modules.auth.schemas import RefreshRequest, TokenResponse, UserCreate, UserLogin, UserResponse

settings = get_settings()
router = APIRouter(prefix="/auth", tags=["Auth"])
login_limiter = build_rate_limiter(settings.auth_rate_limit_requests, settings.auth_rate_limit_period_seconds, "login")
register_limiter = build_rate_limiter(settings.auth_rate_limit_requests, settings.auth_rate_limit_period_seconds, "register")


def issue_tokens(subject: str, response: Response) -> TokenResponse:
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/register", response_model=TokenResponse, status_code=201, dependencies=[Depends(register_limiter)])
async def register(payload: UserCreate, response: Response, database: AsyncDatabase = Depends(get_database)):
    document = {
        "email": payload.email.lower(),
        "hashed_password": await run_in_threadpool(hash_password, payload.password),
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = await database.users.insert_one(document)
    except DuplicateKeyError as exc:
        raise HTTPException(409, "Email уже зарегистрирован") from exc
    return issue_tokens(str(result.inserted_id), response)


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(login_limiter)])
async def login(payload: UserLogin, response: Response, database: AsyncDatabase = Depends(get_database)):
    user = await database.users.find_one({"email": payload.email.lower()})
    hashed = user["hashed_password"] if user is not None else DUMMY_HASH
    valid = await run_in_threadpool(verify_password, payload.password, hashed)
    if user is None or not valid:
        raise unauthorized("Неверный email или пароль")
    return issue_tokens(str(user["_id"]), response)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshRequest, response: Response, database: AsyncDatabase = Depends(get_database)):
    subject = decode_token(payload.refresh_token, "refresh")["sub"]
    if not ObjectId.is_valid(subject) or await database.users.find_one({"_id": ObjectId(subject)}, {"_id": 1}) is None:
        raise unauthorized("Недействительный токен")
    return issue_tokens(subject, response)


@router.get("/me", response_model=UserResponse)
async def me(user: dict = Depends(get_current_user)):
    return {"id": str(user["_id"]), "email": user["email"], "created_at": user["created_at"]}
