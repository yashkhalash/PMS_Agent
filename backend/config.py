import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SETTINGS_PATH = DATA_DIR / "app_settings.json"
REMEMBERED_USER_PATH = DATA_DIR / "remembered_user.json"


@dataclass
class Settings:
    PMS_POLICY_URL: str = "https://pms1.nyusoft.in"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    CHROMA_PATH: str = "./data/chroma"
    COLLECTION_NAME: str = "nyusoft_policies"


_KEYS = set(Settings.__dataclass_fields__)


def _ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    """Load globally persisted app settings from JSON (not .env)."""
    defaults = Settings()
    if SETTINGS_PATH.exists():
        try:
            raw = json.loads(SETTINGS_PATH.read_text())
            values = {k: raw[k] for k in _KEYS if k in raw and raw[k] is not None}
            return Settings(**{**asdict(defaults), **values})
        except (json.JSONDecodeError, OSError):
            return defaults

    # First run: copy non-credential LLM/index values from the environment
    # once, then JSON becomes the only store. Username/password are never saved.
    load_dotenv()
    bootstrapped = Settings(
        PMS_POLICY_URL=os.getenv("PMS_POLICY_URL") or defaults.PMS_POLICY_URL,
        LLM_API_KEY=os.getenv("LLM_API_KEY") or defaults.LLM_API_KEY,
        LLM_MODEL=os.getenv("LLM_MODEL") or defaults.LLM_MODEL,
        LLM_BASE_URL=os.getenv("LLM_BASE_URL") or defaults.LLM_BASE_URL,
        CHROMA_PATH=os.getenv("CHROMA_PATH") or defaults.CHROMA_PATH,
        COLLECTION_NAME=os.getenv("COLLECTION_NAME") or defaults.COLLECTION_NAME,
    )
    save_settings(bootstrapped)
    return bootstrapped


def save_settings(settings: Settings) -> None:
    _ensure_data_dir()
    payload = asdict(settings)
    SETTINGS_PATH.write_text(json.dumps(payload, indent=2))


def load_remembered_username() -> str:
    if not REMEMBERED_USER_PATH.exists():
        return ""
    try:
        raw = json.loads(REMEMBERED_USER_PATH.read_text())
        return str(raw.get("username") or "")
    except (json.JSONDecodeError, OSError):
        return ""


def save_remembered_username(username: str) -> None:
    _ensure_data_dir()
    REMEMBERED_USER_PATH.write_text(
        json.dumps({"username": username}, indent=2)
    )


def clear_remembered_username() -> None:
    if REMEMBERED_USER_PATH.exists():
        try:
            REMEMBERED_USER_PATH.unlink()
        except OSError:
            pass


