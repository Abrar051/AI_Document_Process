from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Document Intelligence API"
    api_prefix: str = "/api/v1"
    mongo_uri: str | None = None
    mongo_host: str | None = None
    mongo_port: int = 27017
    mongo_username: str | None = None
    mongo_password: str | None = None
    mongo_auth_source: str = "admin"
    mongo_srv: bool = False
    mongo_tls: bool = False
    mongo_required: bool = False
    mongo_database: str = "document_intelligence"
    app_encryption_key: str | None = None
    session_cookie_name: str = "di_session"
    session_ttl_seconds: int = Field(default=604800, ge=60)
    session_cookie_secure: bool = False
    session_cookie_samesite: str = "lax"
    bcrypt_rounds: int = Field(default=12, ge=4, le=31)
    builtin_daily_limit: int = Field(default=3, ge=1)
    builtin_per_minute_limit: int = Field(default=2, ge=1)
    llm_provider: str = "groq"
    llm_fallbacks: str = "mock"
    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    ollama_api_key: str | None = None
    ollama_base_url: str = "https://ollama.com/v1"
    ollama_model: str = "gpt-oss:120b"
    upload_dir: str = "data/uploads"
    max_upload_bytes: int = 4 * 1024 * 1024
    max_total_upload_bytes: int = 4 * 1024 * 1024
    max_pdf_pages: int = 1000
    ocr_provider: str = "rapidocr"
    ocr_languages: str = "en"
    semantic_search_limit: int = 200
    worker_concurrency: int = 2
    cors_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def fallback_providers(self) -> list[str]:
        return [name.strip().lower() for name in self.llm_fallbacks.split(",") if name.strip()]

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def _validate_cookie_settings(self) -> "Settings":
        if self.session_cookie_samesite not in {"lax", "strict", "none"}:
            raise ValueError("SESSION_COOKIE_SAMESITE must be 'lax', 'strict', or 'none'.")
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SAMESITE='none' requires SESSION_COOKIE_SECURE=true.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()