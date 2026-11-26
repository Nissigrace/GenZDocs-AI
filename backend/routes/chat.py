from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List, Optional, Tuple

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from backend.config import GEMMA_MODEL
from backend.db.repository import (
    create_conversation,
    delete_last_assistant_message,
    get_conversation,
    get_default_user,
    get_recent_messages,
    get_user_documents_with_chunks,
    rename_conversation,
    save_message,
)
from backend.schemas import ChatRequest, ChatResponse, VoiceCleanRequest, VoiceCleanResponse
from backend.services.ollama_service import (
    OllamaError,
    clean_voice_transcript,
    generate_gemma_chat,
    stream_gemma_chat,
)
from backend.services.rag_service import retrieve_relevant_chunks

router = APIRouter(prefix="/api/chat", tags=["Chat"])


def _derive_title(text: str) -> str:
    """Build a short sidebar title from the user's opening prompt."""
    clean = " ".join(text.split())
    return f"{clean[:42]}..." if len(clean) > 42 else clean


def _format_references(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Convert internal RAG chunk matches into compact UI citation metadata."""
    refs: List[Dict[str, Any]] = []
    for chunk in chunks:
        text = str(chunk.get("text", "")).strip()
        refs.append(
            {
                "document_id": chunk.get("document_id"),
                "filename": chunk.get("filename"),
                "chunk_index": chunk.get("chunk_index"),
                "score": chunk.get("score"),
                "snippet": f"{text[:180]}..." if len(text) > 180 else text,
            }
        )
    return refs


def _load_or_create_conversation(
    user_id: int,
    conversation_id: Optional[str],
    first_message: str,
) -> Tuple[str, str]:
    """Return (conversation_id, conversation_title), creating or auto-titling if needed."""
    if conversation_id:
        conv = get_conversation(conversation_id, user_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        conv_id = conv["id"]
        conv_title = conv["title"]
        if conv_title == "New Conversation" and not conv.get("messages"):
            new_title = _derive_title(first_message)
            rename_conversation(conv_id, user_id, new_title)
            conv_title = new_title
        return conv_id, conv_title

    created = create_conversation(user_id, title=_derive_title(first_message))
    return created["id"], created["title"]


def _retrieve_for_user(user_id: int, query: str, use_rag: bool) -> List[Dict[str, Any]]:
    """Run FAISS semantic retrieval if the user has documents and RAG is enabled."""
    if not use_rag:
        return []
    docs_with_chunks = get_user_documents_with_chunks(user_id)
    if not docs_with_chunks:
        return []
    return retrieve_relevant_chunks(
        user_id=user_id,
        query=query,
        docs_with_chunks=docs_with_chunks,
        top_k=4,
        min_score=0.28,
    )


def _stream_and_persist(
    conv_id: str,
    conv_title: str,
    message: str,
    history_dicts: List[Dict[str, str]],
    retrieved_chunks: List[Dict[str, Any]],
) -> Iterator[str]:
    """Forward Gemma SSE tokens and persist the completed assistant message to PostgreSQL."""
    parts: List[str] = []
    references = _format_references(retrieved_chunks)

    for raw_event in stream_gemma_chat(message, history_dicts, retrieved_chunks=retrieved_chunks):
        line = raw_event.strip()
        if not line.startswith("data:"):
            yield raw_event
            continue

        try:
            payload = json.loads(line[5:].strip())
        except json.JSONDecodeError:
            yield raw_event
            continue

        if payload.get("error"):
            yield raw_event
            return

        if payload.get("token"):
            parts.append(payload["token"])
            yield raw_event
            continue

        if payload.get("done"):
            full_reply = "".join(parts).strip()
            message_id: Optional[int] = None
            if full_reply:
                saved = save_message(
                    conv_id,
                    "assistant",
                    full_reply,
                    references=references,
                )
                message_id = saved["id"]

            done_payload = {
                "done": True,
                "conversation_id": conv_id,
                "conversation_title": conv_title,
                "message_id": message_id,
                "references": references,
            }
            yield f"data: {json.dumps(done_payload)}\n\n"
            return

        yield raw_event


@router.post("/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    """Persist user turn, retrieve relevant document chunks, and stream Gemma via SSE."""
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    try:
        user = get_default_user()
        conv_id, conv_title = _load_or_create_conversation(
            user["id"], payload.conversation_id, message
        )
        history_dicts = get_recent_messages(conv_id, limit=12)
        if not history_dicts and payload.history:
            history_dicts = [{"role": m.role, "content": m.content} for m in payload.history]
        save_message(conv_id, "user", message)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database error: {exc}")

    try:
        retrieved_chunks = _retrieve_for_user(user["id"], message, payload.use_rag)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document retrieval failed: {exc}")

    return StreamingResponse(
        _stream_and_persist(conv_id, conv_title, message, history_dicts, retrieved_chunks),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/regenerate/{conversation_id}")
def regenerate_stream(conversation_id: str, use_rag: bool = True) -> StreamingResponse:
    """Replace the latest assistant reply by re-running Gemma on the last user message."""
    try:
        user = get_default_user()
        conv = get_conversation(conversation_id, user["id"])
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")

        delete_last_assistant_message(conversation_id)
        msgs = get_recent_messages(conversation_id, limit=13)
        if not msgs or msgs[-1]["role"] != "user":
            raise HTTPException(status_code=400, detail="No user message found to regenerate.")

        user_prompt = msgs[-1]["content"]
        history_dicts = msgs[:-1]
        retrieved_chunks = _retrieve_for_user(user["id"], user_prompt, use_rag)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Failed to prepare regeneration: {exc}")

    return StreamingResponse(
        _stream_and_persist(
            conversation_id, conv["title"], user_prompt, history_dicts, retrieved_chunks
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("", response_model=ChatResponse)
def chat_once(payload: ChatRequest) -> ChatResponse:
    """Non-streaming chat endpoint backed by PostgreSQL history and FAISS RAG."""
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    try:
        user = get_default_user()
        conv_id, _ = _load_or_create_conversation(user["id"], payload.conversation_id, message)
        history_dicts = get_recent_messages(conv_id, limit=12)
        if not history_dicts and payload.history:
            history_dicts = [{"role": m.role, "content": m.content} for m in payload.history]
        save_message(conv_id, "user", message)
        retrieved_chunks = _retrieve_for_user(user["id"], message, payload.use_rag)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database / RAG error: {exc}")

    try:
        reply = generate_gemma_chat(message, history_dicts, retrieved_chunks=retrieved_chunks)
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    references = _format_references(retrieved_chunks)
    save_message(conv_id, "assistant", reply, references=references)
    return ChatResponse(
        reply=reply,
        model=GEMMA_MODEL,
        conversation_id=conv_id,
        references=references,
    )


@router.post("/clean-transcript", response_model=VoiceCleanResponse)
def polish_voice_transcript(payload: VoiceCleanRequest) -> VoiceCleanResponse:
    """Fix speech-to-text phonetic errors and punctuation locally using Gemma."""
    cleaned = clean_voice_transcript(payload.transcript)
    return VoiceCleanResponse(cleaned_text=cleaned or payload.transcript.strip())
