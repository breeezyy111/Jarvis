"""Configuration and persistent storage for Jarvis.

Everything Jarvis remembers lives in ~/.jarvis (override with JARVIS_HOME).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import threading
from pathlib import Path

DATA_DIR = Path(os.environ.get("JARVIS_HOME", Path.home() / ".jarvis"))
CONFIG_FILE = DATA_DIR / "config.json"

DEFAULTS = {
    "user_name": "",
    "honorific": "sir",          # "sir", "ma'am", or anything you like
    "city": "",                  # default city for weather
    "gemini_api_key": "",
    "model": "gemini-flash-latest",
    "voice": True,               # speak replies out loud
    "voice_rate": 175,           # words per minute for text-to-speech
}

_lock = threading.Lock()

# Jarvis always works in US Eastern time (EST in winter, EDT in summer).
TIMEZONE_NAME = "America/New_York"
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo(TIMEZONE_NAME)
except Exception:  # no time zone database installed: fall back to fixed EST
    TZ = dt.timezone(dt.timedelta(hours=-5), "EST")


def now() -> dt.datetime:
    """Current time in Eastern time."""
    return dt.datetime.now(TZ)


def today() -> dt.date:
    return now().date()


def from_timestamp(ts: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(ts, TZ)


def _load_dotenv() -> None:
    """Load KEY=VALUE pairs from a .env file next to the project, if present."""
    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if candidate.is_file():
            for line in candidate.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
            break


def load_json(name: str, default):
    """Read a JSON file from the data dir, returning `default` if missing or broken."""
    path = DATA_DIR / name
    try:
        with _lock:
            return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(name: str, data) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / name
    tmp = path.with_suffix(".tmp")
    with _lock:
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(path)


def load_config() -> dict:
    _load_dotenv()
    cfg = dict(DEFAULTS)
    cfg.update(load_json("config.json", {}))
    env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if env_key:
        cfg["gemini_api_key"] = env_key
    if os.environ.get("JARVIS_MODEL"):
        cfg["model"] = os.environ["JARVIS_MODEL"]
    return cfg


def save_config(cfg: dict) -> None:
    save_json("config.json", {k: cfg.get(k, v) for k, v in DEFAULTS.items()})
    try:
        os.chmod(CONFIG_FILE, 0o600)  # the API key lives here; keep it private
    except OSError:
        pass


def is_first_run() -> bool:
    return not CONFIG_FILE.exists()
