"""Application settings loaded from the environment and the project `.env` file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
ENV_FILE: Path = PROJECT_ROOT / ".env"
TEMPLATES_DIR: Path = PROJECT_ROOT / "templates"

# Load `.env` without overriding variables that are already set in the shell.
load_dotenv(ENV_FILE, override=False)


def _env_int(name: str, default: int) -> int:
    raw: str | None = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


LLM_BASE_URL: str = os.environ.get("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY: str = os.environ.get("LLM_API_KEY", "")
LLM_MODEL: str = os.environ.get("LLM_MODEL", "qwen/qwen3-coder-next")
SIM_TIMEOUT_SECONDS: int = _env_int("SIM_TIMEOUT_SECONDS", 15)
SIM_IMAGE_NAME: str = os.environ.get("SIM_IMAGE_NAME", "clocked-sim:local")

# Limits applied by the simulation runner.
SIM_MEMORY_LIMIT: str = "256m"
SIM_CPU_LIMIT: str = "1"
SIM_MAX_OUTPUT_CHARS: int = 20_000
VCD_MAX_EVENTS: int = 50_000
