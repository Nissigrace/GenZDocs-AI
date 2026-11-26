from __future__ import annotations

from typing import List
from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.db.repository import (
    delete_document,
    get_default_user,
    get_document,
    get_user_documents_with_chunks,
    list_documents,
    save_document,
)
from backend.schemas import DocumentDetail, DocumentSummary
from backend.services.doc_processor import (
    MAX_FILE_SIZE_BYTES,
    chunk_text,
    extract_text,
)
from backend.services.rag_service import invalidate_user_index, rebuild_user_index

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.get("", response_model=List[DocumentSummary])
def get_documents() -> List[DocumentSummary]:
    """List all uploaded documents for the active user."""
    try:
        user = get_default_user()
        rows = list_documents(user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")
    return [DocumentSummary(**row) for row in rows]


@router.post("/upload", response_model=List[DocumentSummary], status_code=201)
async def upload_documents(files: List[UploadFile] = File(...)) -> List[DocumentSummary]:
    """Upload one or more PDF, DOCX, or TXT files, chunk them, save to PostgreSQL, and index in FAISS."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    try:
        user = get_default_user()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    uploaded_docs: List[DocumentSummary] = []

    for upload in files:
        filename = upload.filename or "untitled.txt"
        contents = await upload.read()

        if len(contents) > MAX_FILE_SIZE_BYTES:
            max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=400,
                detail=f"{filename} exceeds the {max_mb} MB upload limit.",
            )

        try:
            text, file_type = extract_text(filename, contents)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        chunks = chunk_text(text)
        if not chunks:
            raise HTTPException(
                status_code=400,
                detail=f"Could not extract any chunks from {filename}.",
            )

        try:
            saved = save_document(
                user_id=user["id"],
                filename=filename,
                file_type=file_type,
                file_size=len(contents),
                char_count=len(text),
                chunks=chunks,
            )
            uploaded_docs.append(DocumentSummary(**saved))
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Failed to store {filename}: {exc}")

    # Rebuild the user's FAISS semantic index so new documents are immediately searchable.
    try:
        docs_with_chunks = get_user_documents_with_chunks(user["id"])
        rebuild_user_index(user["id"], docs_with_chunks)
    except Exception as exc:
        invalidate_user_index(user["id"])
        raise HTTPException(status_code=500, detail=f"Saved document(s), but indexing failed: {exc}")

    return uploaded_docs


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document_detail(document_id: str) -> DocumentDetail:
    """Return metadata and chunk list for a single uploaded document."""
    try:
        user = get_default_user()
        doc = get_document(document_id, user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc["chunks"] = list(doc.pop("chunks_json", []) or [])
    return DocumentDetail(**doc)


@router.delete("/{document_id}")
def remove_document(document_id: str) -> dict:
    """Delete an uploaded document from PostgreSQL and refresh the user's FAISS index."""
    try:
        user = get_default_user()
        deleted = delete_document(document_id, user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        docs_with_chunks = get_user_documents_with_chunks(user["id"])
        rebuild_user_index(user["id"], docs_with_chunks)
    except Exception:
        invalidate_user_index(user["id"])

    return {"deleted": True}
