from functools import lru_cache
from typing import List
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


def _inject_password(url: str, password: str) -> str:
    """Replace YOUR_PASSWORD placeholder; URL-encode special characters."""
    if not password:
        return url
    encoded = quote_plus(password)
    return url.replace("YOUR_PASSWORD", encoded)


def _strip_asyncpg_unsupported_query(url: str) -> str:
    """asyncpg does not accept Supabase's ?pgbouncer=true query flag."""
    if "?pgbouncer=true" in url:
        return url.replace("?pgbouncer=true", "")
    if "&pgbouncer=true" in url:
        return url.replace("&pgbouncer=true", "")
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Supabase — set SUPABASE_DB_PASSWORD OR replace YOUR_PASSWORD in URLs below
    SUPABASE_DB_PASSWORD: str = ""

    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres.hlrufxnpeuaeqbwuywvh:YOUR_PASSWORD"
        "@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true"
    )
    SYNC_DATABASE_URL: str = (
        "postgresql+psycopg2://postgres.hlrufxnpeuaeqbwuywvh:YOUR_PASSWORD"
        "@aws-1-ap-northeast-1.pooler.supabase.com:5432/postgres"
    )

    # MIET AI gateway (primary)
    MIET_GATEWAY_URL: str = "https://ai-services.mietjmu.in/gateway/llm/chat"
    MIET_GATEWAY_TOKEN: str = ""
    MIET_LLM_MODEL: str = "qwen3:latest"

    # Legacy AI providers (optional fallback)
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""

    @property
    def use_miet_gateway(self) -> bool:
        return bool(self.MIET_GATEWAY_TOKEN.strip())

    # Encryption
    ENCRYPTION_KEY: str = ""

    # PI-360 university patent catalogue (MIET Jammu)
    PI360_PATENT_API_URL: str = ""
    MIET_UNIVERSITY_NAME: str = (
        "Model Institute of Engineering and Technology Jammu"
    )
    MIET_UNIVERSITY_EMAIL: str = ""
    MIET_UNIVERSITY_PASSWORD: str = ""

    # App
    APP_ENV: str = "development"
    APP_SECRET_KEY: str = "dev-secret-key-change-in-prod"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    DEBUG: bool = True
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:8000"

    @property
    def resolved_database_url(self) -> str:
        url = self.DATABASE_URL
        if "YOUR_PASSWORD" in url and self.SUPABASE_DB_PASSWORD:
            url = _inject_password(url, self.SUPABASE_DB_PASSWORD)
        return _strip_asyncpg_unsupported_query(url)

    @property
    def resolved_sync_database_url(self) -> str:
        url = self.SYNC_DATABASE_URL
        if "YOUR_PASSWORD" in url and self.SUPABASE_DB_PASSWORD:
            return _inject_password(url, self.SUPABASE_DB_PASSWORD)
        return url

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    def assert_database_configured(self) -> None:
        if "YOUR_PASSWORD" in self.resolved_database_url:
            raise ValueError(
                "Database password not set. Add SUPABASE_DB_PASSWORD=your_password "
                "to .env (Supabase → Project Settings → Database password)."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
