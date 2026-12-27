from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database: Path
    eval_enabled: bool

    @classmethod
    def from_environment(cls):
        path = os.getenv("DATABASE_PATH", "data/dellivery.db").strip()
        if not path or path == ":memory:":
            raise ValueError("DATABASE_PATH must point to a file")
        default = "true" if os.getenv("RENDER") == "true" else "false"
        flag = os.getenv("EVAL_ENABLED", default).strip().lower()
        if flag not in {"true", "false"}:
            raise ValueError("EVAL_ENABLED must be true or false")
        return cls(Path(path), flag == "true")
