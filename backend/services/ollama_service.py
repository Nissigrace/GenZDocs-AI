from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List

import requests

from backend.config import GEMMA_MODEL, OLLAMA_URL

# Reuse a single HTTP session for faster connections to local Ollama
_session = requests.Session()

SYSTEM_PROMPT = (
    "You are GenZDocs AI, a helpful, clear, and thoughtful personal AI knowledge assistant. "
    "Explain concepts naturally and accurately, keep answers well-structured using short paragraphs "
    "or bullet points when helpful, and avoid unnecessarily long responses unless the user asks for depth. "
    "Maintain context across follow-up questions. Never fabricate document sources. "
    "If a user message comes from voice dictation and contains minor phonetic typos, spelling variations, "
    "or missing punctuation, silently infer the intended meaning and reply naturally without acting confused."
)


class OllamaError(Exception):
    """Raised when Ollama is unreachable, missing the Gemma model, or returns an error."""


def check_ollama_status() -> Dict[str, object]:
    """Check whether local Ollama is running and if the configured Gemma model is available."""
    try:
        resp = _session.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        if resp.status_code != 200:
            return {
                "ollama_online": False,
                "model_ready": False,
                "installed_models": [],
                "message": f"Ollama returned HTTP {resp.status_code}.",
            }
        models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
        base_name = GEMMA_MODEL.split(":")[0]
        model_ready = any(m == GEMMA_MODEL or m.startswith(f"{base_name}:") for m in models)
        msg = (
            f"Ollama is online and {GEMMA_MODEL} is ready."
            if model_ready
            else f"Ollama is running, but '{GEMMA_MODEL}' is not pulled yet. Run: ollama pull {GEMMA_MODEL}"
        )
        return {
            "ollama_online": True,
            "model_ready": model_ready,
            "installed_models": models,
            "message": msg,
        }
    except requests.ConnectionError:
        return {
            "ollama_online": False,
            "model_ready": False,
            "installed_models": [],
            "message": "Cannot connect to Ollama at http://localhost:11434. Start Ollama first.",
        }
    except Exception as exc:
        return {
            "ollama_online": False,
            "model_ready": False,
            "installed_models": [],
            "message": f"Error checking Ollama: {exc}",
        }


def _build_ollama_messages(
    message: str,
    history: List[Dict[str, str]],
    retrieved_chunks: List[Dict[str, Any]] | None = None,
) -> List[Dict[str, str]]:
    """Combine system instructions, optional RAG context, conversation history, and user query."""
    system_content = SYSTEM_PROMPT
    if retrieved_chunks:
        excerpts = "\n\n---\n\n".join(
            f"[Document: {c['filename']} | Chunk #{c['chunk_index']} | Relevance: {c['score']*100:.1f}%]\n{c['text']}"
            for c in retrieved_chunks
        )
        system_content += (
            "\n\nRelevant excerpts from the user's uploaded documents are below. "
            "If these excerpts help answer the question, ground your answer in them and mention the document filename. "
            "If the excerpts do NOT answer the question, do NOT pretend the answer came from the documents.\n\n"
            f"Retrieved Document Context:\n{excerpts}"
        )

    recent_history = history[-12:]
    return [
        {"role": "system", "content": system_content},
        *recent_history,
        {"role": "user", "content": message},
    ]


def stream_gemma_chat(
    message: str,
    history: List[Dict[str, str]],
    retrieved_chunks: List[Dict[str, Any]] | None = None,
) -> Iterator[str]:
    """
    Stream tokens from local Ollama (Gemma) as Server-Sent Events (SSE) JSON lines.
    Yields formatted SSE chunks so the browser updates live word-by-word.
    """
    payload = {
        "model": GEMMA_MODEL,
        "messages": _build_ollama_messages(message, history, retrieved_chunks),
        "stream": True,
        "options": {"temperature": 0.5},
    }

    try:
        with _session.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            stream=True,
            timeout=(5, 120),
        ) as resp:
            if resp.status_code == 404:
                err_msg = (
                    f"Model '{GEMMA_MODEL}' is not installed in Ollama. "
                    f"Run `ollama pull {GEMMA_MODEL}` in your terminal and try again."
                )
                yield f"data: {json.dumps({'error': err_msg})}\n\n"
                return

            if resp.status_code != 200:
                detail = resp.text[:200] or f"HTTP {resp.status_code}"
                yield f"data: {json.dumps({'error': f'Ollama error: {detail}'})}\n\n"
                return

            for raw_line in resp.iter_lines(decode_unicode=True):
                if not raw_line:
                    continue
                chunk = json.loads(raw_line)
                if chunk.get("error"):
                    yield f"data: {json.dumps({'error': chunk['error']})}\n\n"
                    return
                token = chunk.get("message", {}).get("content", "")
                if token:
                    yield f"data: {json.dumps({'token': token})}\n\n"
                if chunk.get("done"):
                    yield f"data: {json.dumps({'done': True, 'model': GEMMA_MODEL})}\n\n"
                    return

    except requests.ConnectionError:
        err = (
            "Ollama is not running on http://localhost:11434. "
            "Please launch the Ollama app or run `ollama serve`, then retry."
        )
        yield f"data: {json.dumps({'error': err})}\n\n"
    except requests.Timeout:
        yield f"data: {json.dumps({'error': 'Ollama timed out while generating a response.'})}\n\n"
    except Exception as exc:
        yield f"data: {json.dumps({'error': f'Unexpected error talking to Ollama: {exc}'})}\n\n"


def generate_gemma_chat(
    message: str,
    history: List[Dict[str, str]],
    retrieved_chunks: List[Dict[str, Any]] | None = None,
) -> str:
    """Non-streaming helper for direct JSON requests or tests."""
    payload = {
        "model": GEMMA_MODEL,
        "messages": _build_ollama_messages(message, history, retrieved_chunks),
        "stream": False,
        "options": {"temperature": 0.5},
    }
    try:
        resp = _session.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=(5, 120))
    except requests.ConnectionError as exc:
        raise OllamaError(
            "Ollama is not running on http://localhost:11434. Start Ollama and retry."
        ) from exc
    except requests.Timeout as exc:
        raise OllamaError("Ollama timed out while generating a response.") from exc

    if resp.status_code == 404:
        raise OllamaError(
            f"Model '{GEMMA_MODEL}' not found in Ollama. Run: ollama pull {GEMMA_MODEL}"
        )
    if resp.status_code != 200:
        raise OllamaError(f"Ollama returned HTTP {resp.status_code}: {resp.text[:200]}")

    reply = resp.json().get("message", {}).get("content", "").strip()
    if not reply:
        raise OllamaError("Ollama returned an empty response.")
    return reply


def clean_voice_transcript(raw_text: str) -> str:
    """
    Use local Gemma to fix speech-to-text phonetic slips, capitalization, and punctuation
    without altering the speaker's intent or names. Falls back to raw text if Ollama is busy.
    """
    cleaned_raw = " ".join(raw_text.split()).strip()
    if not cleaned_raw:
        return ""

    payload = {
        "model": GEMMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Clean up this raw speech-to-text transcript into natural written English. "
                    "Fix obvious phonetic mishearings, capitalization, and punctuation while keeping "
                    "the speaker's exact question, personal names, and technical terms intact. "
                    "Note that this assistant is named 'GenZDocs AI' (if speech-to-text hears 'Gen Z dogs' or 'genz docs', fix it to 'GenZDocs AI'). "
                    "Return ONLY the corrected text with no quotes, prefix, or explanation."
                ),
            },
            {"role": "user", "content": cleaned_raw},
        ],
        "stream": False,
        "options": {"temperature": 0.1},
    }
    try:
        resp = _session.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=(3, 10))
        if resp.status_code != 200:
            return cleaned_raw
        result = resp.json().get("message", {}).get("content", "").strip()
        if not result:
            return cleaned_raw
        # Guard against overly chatty formatting or surrounding quotes
        return result.strip().strip('"').strip("'") or cleaned_raw
    except Exception:
        return cleaned_raw
