"""Environment-based application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env if present without overriding explicit process env vars.
load_dotenv(BACKEND_DIR / ".env", override=False)


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_cors_origins(value: str | None) -> list[str]:
    if not value:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return [origin.strip() for origin in value.split(",") if origin.strip()]


def normalize_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to use psycopg2 driver consistently."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def mask_database_url(url: str) -> str:
    """Return a safe redacted description of DATABASE_URL with no credentials."""
    if not url:
        return "<unset>"
    if url.startswith("sqlite"):
        return "sqlite (local test database)"
    parsed = urlsplit(url)
    host = parsed.hostname or "unknown-host"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = parsed.path.lstrip("/") or "default"
    return f"{parsed.scheme}://{host}{port}/{db_name}"


@dataclass(frozen=True)
class Settings:
    app_name: str = "Twiggy Genie API"
    app_version: str = "0.1.0"
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))

    # Database (Supabase PostgreSQL via backend/.env)
    database_url: str = field(
        default_factory=lambda: normalize_database_url(os.getenv("DATABASE_URL", ""))
    )
    sql_echo: bool = field(default_factory=lambda: _parse_bool(os.getenv("SQL_ECHO"), False))

    # Auth (used starting in M2)
    jwt_secret_key: str = field(default_factory=lambda: os.getenv("JWT_SECRET_KEY", ""))
    jwt_algorithm: str = field(default_factory=lambda: os.getenv("JWT_ALGORITHM", "HS256"))
    jwt_expire_minutes: int = field(
        default_factory=lambda: int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    )

    # AI (used starting in M5)
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    mcp_server_url: str = field(
        default_factory=lambda: os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000/mcp")
    )
    agent_max_tool_steps: int = field(
        default_factory=lambda: int(os.getenv("AGENT_MAX_TOOL_STEPS", "8"))
    )

    # Dataset location (read-only official dataset)
    dataset_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("DATASET_DIR", str(PROJECT_ROOT / "dataset" / "twiggy_genie_v1"))
        )
    )

    # Configurable commerce & security parameters
    delivery_fee: int = field(default_factory=lambda: int(os.getenv("DELIVERY_FEE", "0")))
    tax_rate: float = field(default_factory=lambda: float(os.getenv("TAX_RATE", "0.0")))
    high_value_threshold: int = field(
        default_factory=lambda: int(os.getenv("HIGH_VALUE_THRESHOLD", "2000"))
    )
    confirmation_ttl_minutes: int = field(
        default_factory=lambda: int(os.getenv("CONFIRMATION_TTL_MINUTES", "5"))
    )
    order_sim_auto_enabled: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("ORDER_SIM_AUTO_ENABLED"), False)
    )
    order_sim_step_seconds: float = field(
        default_factory=lambda: float(os.getenv("ORDER_SIM_STEP_SECONDS", "10.0"))
    )

    cors_origins: list[str] = field(
        default_factory=lambda: _parse_cors_origins(os.getenv("CORS_ORIGINS"))
    )

    def resolved_dataset_dir(self) -> Path:
        if self.dataset_dir.is_absolute():
            return self.dataset_dir
        return (BACKEND_DIR / self.dataset_dir).resolve()

    def masked_database_url(self) -> str:
        return mask_database_url(self.database_url)

    def is_gemini_configured(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return key.lower() not in {"", "your-gemini-api-key", "your_gemini_api_key", "replace-me"}


def get_settings() -> Settings:
    """Return a fresh Settings snapshot from current environment."""
    return Settings()


settings = get_settings()
