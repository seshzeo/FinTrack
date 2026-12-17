import secrets
from functools import lru_cache

from typing import Literal

from pydantic import PositiveInt, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}


class Settings(BaseSettings):
    app_name: str = "FinTrack"
    app_env: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"

    mongodb_uri: str = "mongodb://127.0.0.1:27017"
    mongodb_database: str = "fintrack"
    mongo_max_pool_size: int = 10
    mongo_min_pool_size: int = 0
    mongo_server_selection_timeout_ms: int = 3000

    cors_origins: list[str] = ["http://localhost:5173"]

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: PositiveInt = 30
    refresh_token_expire_days: PositiveInt = 30

    rate_limit_requests: PositiveInt = 100
    rate_limit_period_seconds: PositiveInt = 60
    auth_rate_limit_requests: PositiveInt = 5
    auth_rate_limit_period_seconds: PositiveInt = 300
    redis_url: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _validate_security(self) -> "Settings":
        if self.jwt_algorithm not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(
                f"JWT_ALGORITHM должен быть одним из {sorted(_ALLOWED_JWT_ALGORITHMS)}"
            )
        if self.app_env == "production":
            required_bytes = int(self.jwt_algorithm[2:]) // 8
            if len(self.jwt_secret_key.strip().encode("utf-8")) < required_bytes:
                raise ValueError(
                    f"В production JWT_SECRET_KEY должен содержать не менее {required_bytes} байт"
                )
            if "*" in self.cors_origins:
                raise ValueError("В production CORS_ORIGINS должен содержать явные origins")
        elif not self.jwt_secret_key:
            # Dev-фолбэк: эфемерный секрет, токены инвалидируются при перезапуске.
            self.jwt_secret_key = secrets.token_urlsafe(48)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
