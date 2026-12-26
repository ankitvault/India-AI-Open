import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_env: str
    app_port: int
    database_url: str
    eval_enabled: bool

    @classmethod
    def from_environment(cls) -> "Settings":
        app_env = os.getenv("APP_ENV", "development").strip().lower()
        if app_env not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test, or production")

        raw_port = os.getenv("APP_PORT", "8000").strip()
        try:
            app_port = int(raw_port)
        except ValueError as exc:
            raise ValueError("APP_PORT must be an integer") from exc
        if not 1 <= app_port <= 65535:
            raise ValueError("APP_PORT must be between 1 and 65535")

        database_url = os.getenv("DATABASE_URL", "sqlite:///./data/dellivery.db").strip()
        if not database_url.startswith("sqlite:///"):
            raise ValueError("Only sqlite:/// DATABASE_URL values are supported")

        raw_eval = os.getenv("EVAL_ENABLED", "false").strip().lower()
        if raw_eval not in {"true", "false"}:
            raise ValueError("EVAL_ENABLED must be true or false")

        return cls(
            app_env=app_env,
            app_port=app_port,
            database_url=database_url,
            eval_enabled=raw_eval == "true",
        )

    @property
    def sqlite_path(self) -> Path:
        prefix = "sqlite:///"
        return Path(self.database_url[len(prefix):])
