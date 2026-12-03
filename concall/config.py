"""All settings come from environment variables (optionally loaded from .env)."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())

DATA = Path(os.getenv("DATA_DIR", ROOT / "data"))
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-flash-latest")
LLM_MIN_INTERVAL = float(os.getenv("LLM_MIN_INTERVAL", "7"))
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "60"))
LOOKBACK_DAYS = int(os.getenv("LOOKBACK_DAYS", "3"))
BACKFILL_ON_START = os.getenv("BACKFILL_ON_START", "1") == "1"
BACKFILL_DAYS = int(os.getenv("BACKFILL_DAYS", "120"))
PORT = int(os.getenv("PORT", "8000"))
MAX_ATTEMPTS = 5


def companies():
    return json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
