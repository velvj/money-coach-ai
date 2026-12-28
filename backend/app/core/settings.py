"""Typed settings from the environment (PRD F1: pydantic-settings, `.env.example` committed).

Inside Docker, Compose passes the values (service names as hosts). On the laptop, the repo-root
`.env` is read and the hosts default to localhost. Fields are added by the feature that needs them.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

_REPO_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_REPO_ROOT_ENV, env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    llm_mode: Literal["fake", "recorded", "live"] = "fake"  # ARCHITECTURE 10.1

    # Postgres: runtime role mc_app (RLS applies); migrations use mc_owner (DB_DESIGN section 3)
    # 127.0.0.1, not localhost: on Windows "localhost" tries ::1 first and waits ~2 s per connection,
    # because Compose publishes ports on 127.0.0.1 only
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "moneycoach"
    mc_app_pw: SecretStr = SecretStr("")
    mc_owner_pw: SecretStr = SecretStr("")

    # 127.0.0.1 for the same reason as db_host
    redis_url: str = "redis://127.0.0.1:6379/0"
    kafka_bootstrap: str = "127.0.0.1:9092"

    # Tracing (ADR-0006). Tests switch it off in tests/conftest.py; Compose points the exporter at Jaeger.
    otel_enabled: bool = True
    otel_exporter_otlp_endpoint: str = "http://localhost:4318"  # OTLP/HTTP; /v1/traces is appended

    # Ed25519 key pairs made by `uv run task keys` (ADR-0008). Git-ignored; Compose mounts them read-only.
    keys_dir: Path = _REPO_ROOT_ENV.parent / "keys"

    def _url(self, user: str, password: SecretStr) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=user,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    @property
    def database_url(self) -> URL:
        return self._url("mc_app", self.mc_app_pw)

    @property
    def migration_database_url(self) -> URL:
        return self._url("mc_owner", self.mc_owner_pw)


@lru_cache
def get_settings() -> Settings:
    return Settings()
