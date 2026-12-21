from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(WORKSPACE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "TOI – Unified Investigation Intelligence Platform"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "toi-poc-dev-secret-change-me-in-production-32bytes"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'toi.db').as_posix()}"

    STORAGE_BACKEND: str = "local"
    STORAGE_ROOT: str = str(BACKEND_DIR / "data" / "storage")
    MAX_EVIDENCE_UPLOAD_MB: int = 50
    ALLOWED_EVIDENCE_EXTENSIONS: str = ".pdf,.txt,.csv,.json,.png,.jpg,.jpeg,.mp4,.avi,.mov"

    OSINT_ALLOW_LIVE_QUERIES: bool = True
    OSINT_HTTP_TIMEOUT_SECONDS: int = 12
    SERPAPI_API_KEY: str = ""
    BING_SEARCH_API_KEY: str = ""

    SEED_DEMO_DATA: bool = False

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_extensions_list(self) -> List[str]:
        return [
            ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
            for ext in self.ALLOWED_EVIDENCE_EXTENSIONS.split(",")
            if ext.strip()
        ]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_EVIDENCE_UPLOAD_MB * 1024 * 1024

    @property
    def resolved_storage_root(self) -> Path:
        path = Path(self.STORAGE_ROOT)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path.resolve()

    @property
    def resolved_database_url(self) -> str:
        url = (self.DATABASE_URL or "").strip()
        if not url:
            abs_path = (BACKEND_DIR / "data" / "toi.db").resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path.as_posix()}"
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        if url.startswith("sqlite:///./"):
            rel = url.replace("sqlite:///./", "", 1)
            abs_path = (BACKEND_DIR / rel).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path.as_posix()}"
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            db_part = url.replace("sqlite:///", "", 1)
            db_path = Path(db_part)
            if not db_path.is_absolute():
                db_path = (BACKEND_DIR / db_path).resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{db_path.as_posix()}"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
