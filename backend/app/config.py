from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


@dataclass(frozen=True)
class Settings:
    tms_base_url: str
    database_path: str
    eval_hooks: bool


def load_settings() -> Settings:
    """Real environment variables win over the .env file."""
    values = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    values.update(os.environ)
    return Settings(
        tms_base_url=values.get("TMS_BASE_URL") or "https://d2fx6o52qv8n2b.cloudfront.net",
        database_path=(values.get("DATABASE_URL") or "sqlite:///./ndr.db").removeprefix("sqlite:///"),
        eval_hooks=values.get("EVAL_HOOKS_ENABLED", "").lower() in ("1", "true", "yes"),
    )
