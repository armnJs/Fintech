from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    app_name: str = "Recover-IQ API"
    database_url: str = f"sqlite:///{(BASE_DIR / 'recover_iq.db').as_posix()}"
    # Deterministic dev Fernet key (override via RECOVERIQ_ENCRYPTION_KEY in production)
    encryption_key: str = "m-5R9n7vK2xQ8pL4wZ1yC6bN0jH3fD5gT9sA2eU4iO8="
    jwt_secret: str = "dev-jwt-secret-change-in-production-recoveriq-2026"
    jwt_expire_minutes: int = 480
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    class Config:
        env_prefix = "RECOVERIQ_"


@lru_cache
def get_settings() -> Settings:
    return Settings()
