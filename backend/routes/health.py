from __future__ import annotations

from fastapi import APIRouter

from backend.config import APP_NAME, GEMMA_MODEL
from backend.db.connection import check_postgres_status
from backend.schemas import HealthResponse
from backend.services.ollama_service import check_ollama_status

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Report FastAPI, local Ollama (Gemma), and PostgreSQL readiness."""
    ollama = check_ollama_status()
    postgres = check_postgres_status()
    return HealthResponse(
        status="online",
        app_name=APP_NAME,
        ollama_online=bool(ollama["ollama_online"]),
        gemma_model=GEMMA_MODEL,
        model_ready=bool(ollama["model_ready"]),
        installed_models=list(ollama["installed_models"]),  # type: ignore[arg-type]
        postgres_online=bool(postgres["postgres_online"]),
        postgres_message=str(postgres["message"]),
        message=str(ollama["message"]),
    )
