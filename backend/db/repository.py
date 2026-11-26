from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

from backend.db.connection import get_db_connection


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

def get_default_user() -> Dict[str, Any]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, email, theme, created_at FROM users ORDER BY id ASC LIMIT 1;")
            row = cur.fetchone()
            if row:
                return dict(row)
            cur.execute(
                "INSERT INTO users (name, email, theme) VALUES (%s, %s, %s) RETURNING id, name, email, theme, created_at;",
                ("Nissi Grace", "nissi@genzdocs.local", "dark"),
            )
            return dict(cur.fetchone())


def update_user(
    user_id: int,
    name: Optional[str] = None,
    email: Optional[str] = None,
    theme: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    fields: List[str] = []
    values: List[Any] = []
    if name is not None:
        fields.append("name = %s")
        values.append(name.strip())
    if email is not None:
        fields.append("email = %s")
        values.append(email.strip().lower())
    if theme is not None:
        fields.append("theme = %s")
        values.append(theme)
    if not fields:
        return get_default_user()

    values.append(user_id)
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE users SET {', '.join(fields)} WHERE id = %s RETURNING id, name, email, theme, created_at;",
                tuple(values),
            )
            row = cur.fetchone()
            return dict(row) if row else None


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------

def create_conversation(user_id: int, title: str = "New Conversation") -> Dict[str, Any]:
    conv_id = str(uuid.uuid4())
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO conversations (id, user_id, title)
                VALUES (%s, %s, %s)
                RETURNING id::text, user_id, title, created_at, updated_at;
                """,
                (conv_id, user_id, title),
            )
            return dict(cur.fetchone())


def list_conversations(user_id: int, search: str = "") -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if search.strip():
                cur.execute(
                    """
                    SELECT id::text, user_id, title, created_at, updated_at
                    FROM conversations
                    WHERE user_id = %s AND title ILIKE %s
                    ORDER BY updated_at DESC;
                    """,
                    (user_id, f"%{search.strip()}%"),
                )
            else:
                cur.execute(
                    """
                    SELECT id::text, user_id, title, created_at, updated_at
                    FROM conversations
                    WHERE user_id = %s
                    ORDER BY updated_at DESC;
                    """,
                    (user_id,),
                )
            return [dict(r) for r in cur.fetchall()]


def get_conversation(conversation_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, user_id, title, created_at, updated_at
                FROM conversations
                WHERE id = %s::uuid AND user_id = %s;
                """,
                (conversation_id, user_id),
            )
            conv = cur.fetchone()
            if not conv:
                return None

            cur.execute(
                """
                SELECT id, conversation_id::text, role, content, references_json, created_at
                FROM messages
                WHERE conversation_id = %s::uuid
                ORDER BY id ASC;
                """,
                (conversation_id,),
            )
            messages = [
                {
                    "id": m["id"],
                    "role": m["role"],
                    "content": m["content"],
                    "references": m["references_json"] or [],
                    "created_at": m["created_at"],
                }
                for m in cur.fetchall()
            ]
            result = dict(conv)
            result["messages"] = messages
            return result


def rename_conversation(conversation_id: str, user_id: int, title: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE conversations
                SET title = %s, updated_at = NOW()
                WHERE id = %s::uuid AND user_id = %s
                RETURNING id::text, user_id, title, created_at, updated_at;
                """,
                (title.strip(), conversation_id, user_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None


def delete_conversation(conversation_id: str, user_id: int) -> bool:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM conversations WHERE id = %s::uuid AND user_id = %s;",
                (conversation_id, user_id),
            )
            return cur.rowcount > 0


def clear_conversation_messages(conversation_id: str, user_id: int) -> bool:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM conversations WHERE id = %s::uuid AND user_id = %s;",
                (conversation_id, user_id),
            )
            if not cur.fetchone():
                return False
            cur.execute("DELETE FROM messages WHERE conversation_id = %s::uuid;", (conversation_id,))
            cur.execute(
                "UPDATE conversations SET title = %s, updated_at = NOW() WHERE id = %s::uuid;",
                ("New Conversation", conversation_id),
            )
            return True


def clear_all_conversations(user_id: int) -> int:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM conversations WHERE user_id = %s;", (user_id,))
            return int(cur.rowcount)


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

def save_message(
    conversation_id: str,
    role: str,
    content: str,
    references: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    refs_json = json.dumps(references or [])
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO messages (conversation_id, role, content, references_json)
                VALUES (%s::uuid, %s, %s, %s::jsonb)
                RETURNING id, conversation_id::text, role, content, references_json, created_at;
                """,
                (conversation_id, role, content, refs_json),
            )
            row = dict(cur.fetchone())
            cur.execute(
                "UPDATE conversations SET updated_at = NOW() WHERE id = %s::uuid;",
                (conversation_id,),
            )
            row["references"] = row.pop("references_json") or []
            return row


def get_recent_messages(conversation_id: str, limit: int = 12) -> List[Dict[str, str]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT role, content
                FROM messages
                WHERE conversation_id = %s::uuid
                ORDER BY id DESC
                LIMIT %s;
                """,
                (conversation_id, limit),
            )
            rows = cur.fetchall()
            return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def delete_last_assistant_message(conversation_id: str) -> Optional[str]:
    """Remove the latest assistant message (for Regenerate) and return the last user prompt."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, role, content
                FROM messages
                WHERE conversation_id = %s::uuid
                ORDER BY id DESC
                LIMIT 2;
                """,
                (conversation_id,),
            )
            rows = cur.fetchall()
            if not rows:
                return None
            if rows[0]["role"] == "assistant":
                cur.execute("DELETE FROM messages WHERE id = %s;", (rows[0]["id"],))
                return str(rows[1]["content"]) if len(rows) > 1 and rows[1]["role"] == "user" else None
            if rows[0]["role"] == "user":
                return str(rows[0]["content"])
            return None


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

def save_document(
    user_id: int,
    filename: str,
    file_type: str,
    file_size: int,
    char_count: int,
    chunks: List[str],
) -> Dict[str, Any]:
    doc_id = str(uuid.uuid4())
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO documents (id, user_id, filename, file_type, file_size, char_count, chunk_count, chunks_json)
                VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s::jsonb)
                RETURNING id::text, user_id, filename, file_type, file_size, char_count, chunk_count, uploaded_at;
                """,
                (doc_id, user_id, filename, file_type, file_size, char_count, len(chunks), json.dumps(chunks)),
            )
            return dict(cur.fetchone())


def list_documents(user_id: int) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, user_id, filename, file_type, file_size, char_count, chunk_count, uploaded_at
                FROM documents
                WHERE user_id = %s
                ORDER BY uploaded_at DESC;
                """,
                (user_id,),
            )
            return [dict(r) for r in cur.fetchall()]


def get_document(document_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, user_id, filename, file_type, file_size, char_count, chunk_count, chunks_json, uploaded_at
                FROM documents
                WHERE id = %s::uuid AND user_id = %s;
                """,
                (document_id, user_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None


def get_user_documents_with_chunks(user_id: int) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, filename, chunks_json
                FROM documents
                WHERE user_id = %s
                ORDER BY uploaded_at ASC;
                """,
                (user_id,),
            )
            return [
                {"id": r["id"], "filename": r["filename"], "chunks": list(r["chunks_json"] or [])}
                for r in cur.fetchall()
            ]


def delete_document(document_id: str, user_id: int) -> bool:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM documents WHERE id = %s::uuid AND user_id = %s;",
                (document_id, user_id),
            )
            return cur.rowcount > 0
