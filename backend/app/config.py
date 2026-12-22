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
    tms_api_key: str = field(default="", repr=False)  # for the poller and the demo page
    poll_seconds: int = 0  # 0 turns the poller off
    contact_within_hours: int = 24
    reminder_minutes: int = 120
    demo_page: bool = False
    ops_username: str = ""  # the ops console is off without a login
    ops_password: str = field(default="", repr=False)
    session_secret: str = field(default="", repr=False)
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

    def flag(name: str, default: str) -> bool:
        return (values.get(name) or default).lower() in ("1", "true", "yes")

    database = (values.get("DATABASE_URL") or "sqlite:///./ndr.db").removeprefix("sqlite:///")
    if volume := values.get("RAILWAY_VOLUME_MOUNT_PATH"):
        # Railway wipes every other folder on each deploy, and with it who said
        # STOP. So its volume wins over a DATABASE_URL copied from a laptop.
        database = f"{volume.rstrip('/')}/{Path(database).name}"
    return Settings(
        tms_base_url=values.get("TMS_BASE_URL") or "https://d2fx6o52qv8n2b.cloudfront.net",
        database_path=database,
        eval_hooks=flag("EVAL_HOOKS_ENABLED", "false"),
        tms_api_key=values.get("TMS_API_KEY", ""),
        poll_seconds=int(values.get("POLL_SECONDS") or 300),
        contact_within_hours=int(values.get("CONTACT_WITHIN_HOURS") or 24),
        reminder_minutes=int(values.get("REMINDER_MINUTES") or 120),
        demo_page=flag("DEMO_PAGE_ENABLED", "true"),
        ops_username=values.get("OPS_USERNAME", ""),
        ops_password=values.get("OPS_PASSWORD", ""),
        session_secret=values.get("SESSION_SECRET", ""),
        llm_api_key=values.get("LLM_API_KEY", ""),
        llm_model=values.get("LLM_MODEL") or "sarvam-105b",
        llm_base_url=values.get("LLM_BASE_URL") or "https://api.sarvam.ai/v1",
    )
