from __future__ import annotations

import getpass
import os
from pathlib import Path
from dotenv import load_dotenv  # type: ignore[import-untyped]

# Load environment variables from project root .env if present
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "GenZDocs AI"
APP_VERSION = "4.0.0"

# Local Ollama configuration
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
GEMMA_MODEL = os.getenv("GEMMA_MODEL", "gemma3:4b")

# PostgreSQL connection string (defaults to local Homebrew PostgreSQL db 'genzdocs')
_DEFAULT_PG_USER = getpass.getuser()
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql://{_DEFAULT_PG_USER}@localhost:5432/genzdocs",
)

# Frontend directory served by FastAPI
FRONTEND_DIR = BASE_DIR / "frontend"
