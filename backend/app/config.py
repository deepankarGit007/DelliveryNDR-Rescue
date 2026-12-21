from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


@dataclass(frozen=True)
class Settings:
    tms_base_url: str
    database_path: str
    eval_hooks: bool
    llm_api_key: str = field(default="", repr=False)
    llm_model: str = ""
    llm_base_url: str = "https://api.sarvam.ai/v1"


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
        llm_api_key=values.get("LLM_API_KEY", ""),
        llm_model=values.get("LLM_MODEL") or "sarvam-105b",
        llm_base_url=values.get("LLM_BASE_URL") or "https://api.sarvam.ai/v1",
    )
