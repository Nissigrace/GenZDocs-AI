from __future__ import annotations

from typing import List
from fastapi import APIRouter, HTTPException, Query

from backend.db.repository import (
    clear_all_conversations,
    clear_conversation_messages,
    create_conversation,
    delete_conversation,
    get_conversation,
    get_default_user,
    list_conversations,
    rename_conversation,
)
from backend.schemas import (
    ConversationCreateRequest,
    ConversationDetail,
    ConversationRenameRequest,
    ConversationSummary,
)

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


@router.get("", response_model=List[ConversationSummary])
def get_conversations(search: str = Query(default="", description="Optional title filter")) -> List[ConversationSummary]:
    """List recent conversations for the active user, optionally filtered by title."""
    try:
        user = get_default_user()
        rows = list_conversations(user["id"], search=search)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")
    return [ConversationSummary(**row) for row in rows]


@router.post("", response_model=ConversationDetail, status_code=201)
def post_conversation(payload: ConversationCreateRequest) -> ConversationDetail:
    """Create a new empty conversation in PostgreSQL."""
    title = payload.title.strip() or "New Conversation"
    try:
        user = get_default_user()
        created = create_conversation(user["id"], title=title)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")
    return ConversationDetail(**created, messages=[])


@router.delete("")
def wipe_conversations() -> dict:
    """Delete all conversations for the active user."""
    try:
        user = get_default_user()
        deleted = clear_all_conversations(user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")
    return {"deleted": deleted}


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation_detail(conversation_id: str) -> ConversationDetail:
    """Fetch a single conversation and all of its stored messages."""
    try:
        user = get_default_user()
        convo = get_conversation(conversation_id, user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not convo:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationDetail(**convo)


@router.patch("/{conversation_id}", response_model=ConversationSummary)
def patch_conversation_title(conversation_id: str, payload: ConversationRenameRequest) -> ConversationSummary:
    """Rename an existing conversation."""
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty.")

    try:
        user = get_default_user()
        updated = rename_conversation(conversation_id, user["id"], title)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not updated:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationSummary(**updated)


@router.delete("/{conversation_id}/messages")
def clear_messages(conversation_id: str) -> dict:
    """Remove all messages inside a conversation without deleting the conversation."""
    try:
        user = get_default_user()
        cleared = clear_conversation_messages(conversation_id, user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not cleared:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"cleared": True}


@router.delete("/{conversation_id}")
def remove_conversation(conversation_id: str) -> dict:
    """Delete a conversation and all of its messages."""
    try:
        user = get_default_user()
        deleted = delete_conversation(conversation_id, user["id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True}
