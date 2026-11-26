from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Ensure project root is on sys.path whether started from root or backend/
ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.config import APP_NAME, APP_VERSION, FRONTEND_DIR
from backend.db.connection import init_db
from backend.routes import chat, conversations, documents, health, users


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize PostgreSQL tables on startup when PostgreSQL is reachable."""
    try:
        init_db()
    except Exception as exc:
        # Keep the server bootable so /api/health can report PostgreSQL status clearly.
        print(f"[startup warning] PostgreSQL init skipped: {exc}")
    yield


app = FastAPI(
    title=APP_NAME,
    description="Personal AI Knowledge Assistant powered by FastAPI, Ollama (Gemma), PostgreSQL, and FAISS.",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(health.router)
app.include_router(users.router)
app.include_router(conversations.router)
app.include_router(documents.router)
app.include_router(chat.router)

# Serve the HTML/CSS/JS frontend directly from FastAPI at http://127.0.0.1:8000/
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
