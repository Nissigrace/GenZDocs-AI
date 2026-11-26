from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """Single message turn inside a conversation."""
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    """Payload sent by the frontend when asking GenZDocs AI a question."""
    message: str = Field(..., min_length=1, description="Latest user message")
    conversation_id: Optional[str] = Field(
        default=None,
        description="Existing PostgreSQL conversation ID; if omitted, a new conversation is created",
    )
    history: List[ChatMessage] = Field(
        default_factory=list,
        description="Optional fallback history if conversation_id is omitted",
    )
    use_rag: bool = Field(
        default=True,
        description="Whether to retrieve relevant chunks from uploaded documents",
    )


class ChatResponse(BaseModel):
    """Non-streaming response schema."""
    reply: str
    model: str
    conversation_id: Optional[str] = None
    references: List[Dict[str, Any]] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Status reported by /api/health."""
    status: str
    app_name: str
    ollama_online: bool
    gemma_model: str
    model_ready: bool
    installed_models: List[str]
    postgres_online: bool
    postgres_message: str
    message: str


class UserResponse(BaseModel):
    """User profile returned by /api/users/me."""
    id: int
    name: str
    email: Optional[str] = None
    theme: Literal["dark", "light"] = "dark"


class UserUpdateRequest(BaseModel):
    """Partial user profile update."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    email: Optional[str] = Field(default=None, max_length=255)
    theme: Optional[Literal["dark", "light"]] = None


class ConversationCreateRequest(BaseModel):
    """Payload to create a new conversation."""
    title: str = Field(default="New Conversation", min_length=1, max_length=200)


class ConversationRenameRequest(BaseModel):
    """Payload to rename an existing conversation."""
    title: str = Field(..., min_length=1, max_length=200)


class MessageRecord(BaseModel):
    """Stored message record returned inside a conversation."""
    id: int
    role: Literal["user", "assistant"]
    content: str
    references: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class ConversationSummary(BaseModel):
    """Lightweight conversation entry for the sidebar list."""
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ConversationDetail(BaseModel):
    """Full conversation including all saved messages."""
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageRecord] = Field(default_factory=list)


class DocumentSummary(BaseModel):
    """Metadata for an uploaded document."""
    id: str
    filename: str
    file_type: str
    file_size: int
    char_count: int
    chunk_count: int
    status: str = "indexed"
    uploaded_at: datetime


class DocumentDetail(DocumentSummary):
    """Document metadata plus stored text chunks."""
    chunks: List[str] = Field(default_factory=list)


class VoiceCleanRequest(BaseModel):
    """Raw browser speech-to-text transcript to clean locally with Gemma."""
    transcript: str = Field(..., min_length=1, max_length=4000)


class VoiceCleanResponse(BaseModel):
    """Cleaned transcript returned to the frontend."""
    cleaned_text: str
