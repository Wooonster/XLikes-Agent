import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Base Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / os.getenv("DATA_DIR", "data")
OUTPUT_DIR = BASE_DIR / os.getenv("OUTPUT_DIR", "output")

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


def _get_int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default

# LLM Configuration
LM_STUDIO_API_BASE = os.getenv("LM_STUDIO_API_BASE", "http://127.0.0.1:1234/v1")
LM_STUDIO_API_KEY = os.getenv("LM_STUDIO_API_KEY", "lm-studio")
LM_STUDIO_MODEL_NAME = os.getenv("LM_STUDIO_MODEL_NAME", "qwen/qwen3-4b-2507")
TAGS_KEEP_FILE = Path(os.getenv("TAGS_KEEP_FILE", str(BASE_DIR / "keep.txt"))).expanduser()

# Twitter Configuration
TWITTER_BEARER_TOKEN = os.getenv("TWITTER_BEARER_TOKEN")

# Obsidian Sync Configuration
OBSIDIAN_VAULT_PATH = os.getenv("OBSIDIAN_VAULT_PATH")
OBSIDIAN_XLIKE_ROOT = os.getenv("OBSIDIAN_XLIKE_ROOT", "x-like")
OBSIDIAN_SYNC_ITEMS_LIMIT = _get_int_env("OBSIDIAN_SYNC_ITEMS_LIMIT", 20)
OBSIDIAN_CLI_BIN = os.getenv("OBSIDIAN_CLI_BIN", "obsidian")
