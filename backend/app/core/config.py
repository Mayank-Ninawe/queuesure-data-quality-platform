from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "QueueSure API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"

    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    database_url: str | None = None

    jwt_audience: str = "authenticated"
    admin_user_ids: str = ""

    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def supabase_base_url(self) -> str | None:
        value = (self.supabase_url or "").strip()
        return value.rstrip("/") or None

    @property
    def supabase_issuer(self) -> str | None:
        if not self.supabase_base_url:
            return None
        return f"{self.supabase_base_url}/auth/v1"

    @property
    def supabase_jwks_url(self) -> str | None:
        if not self.supabase_base_url:
            return None
        return f"{self.supabase_base_url}/auth/v1/.well-known/jwks.json"

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def admin_user_id_list(self) -> set[str]:
        return {
            value.strip()
            for value in self.admin_user_ids.split(",")
            if value.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
