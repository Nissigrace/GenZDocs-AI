from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# Prevent OpenMP thread conflicts between PyTorch and FAISS on macOS
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

_faiss: Any = faiss

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384
_embedding_model: Optional[SentenceTransformer] = None


def _get_embedding_model() -> SentenceTransformer:
    """Lazy-load Sentence Transformers once so server startup stays fast."""
    global _embedding_model, EMBEDDING_DIM
    if _embedding_model is None:
        try:
            _embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
        except Exception:
            _embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
        dim_fn = getattr(_embedding_model, "get_embedding_dimension", None)
        dim_val = dim_fn() if callable(dim_fn) else _embedding_model.get_sentence_embedding_dimension()
        EMBEDDING_DIM = int(dim_val or 384)
    return _embedding_model


@dataclass
class ChunkMeta:
    document_id: str
    filename: str
    chunk_index: int
    text: str


@dataclass
class UserFAISSIndex:
    index: Any
    metadata: List[ChunkMeta]


# Per-user in-memory FAISS index covering ALL uploaded documents of that user
_user_indexes: Dict[int, UserFAISSIndex] = {}


def rebuild_user_index(user_id: int, docs_with_chunks: List[Dict[str, Any]]) -> Optional[UserFAISSIndex]:
    """Build a unified FAISS IndexFlatIP (cosine similarity) over all documents of a user."""
    metadata: List[ChunkMeta] = []
    texts: List[str] = []

    for doc in docs_with_chunks:
        doc_id = str(doc["id"])
        filename = str(doc["filename"])
        for idx, chunk_text in enumerate(doc.get("chunks", []), start=1):
            metadata.append(
                ChunkMeta(
                    document_id=doc_id,
                    filename=filename,
                    chunk_index=idx,
                    text=chunk_text,
                )
            )
            texts.append(chunk_text)

    if not texts:
        _user_indexes.pop(user_id, None)
        return None

    model = _get_embedding_model()
    raw_embeddings = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
    embeddings = np.asarray(raw_embeddings, dtype="float32")
    _faiss.normalize_L2(embeddings)

    index: Any = _faiss.IndexFlatIP(EMBEDDING_DIM)
    index.add(embeddings)

    entry = UserFAISSIndex(index=index, metadata=metadata)
    _user_indexes[user_id] = entry
    return entry


def invalidate_user_index(user_id: int) -> None:
    _user_indexes.pop(user_id, None)


def retrieve_relevant_chunks(
    user_id: int,
    query: str,
    docs_with_chunks: List[Dict[str, Any]],
    top_k: int = 4,
    min_score: float = 0.28,
) -> List[Dict[str, Any]]:
    """
    Convert the user's question into an embedding and retrieve the most relevant
    document chunks across all uploaded documents for that user.
    """
    if not docs_with_chunks:
        return []

    entry = _user_indexes.get(user_id)
    if entry is None:
        entry = rebuild_user_index(user_id, docs_with_chunks)

    if entry is None or not entry.metadata:
        return []

    t0 = time.perf_counter()
    model = _get_embedding_model()
    q_emb = model.encode([query], convert_to_numpy=True, show_progress_bar=False)
    q_emb = np.asarray(q_emb, dtype="float32")
    _faiss.normalize_L2(q_emb)

    k = min(max(1, top_k), len(entry.metadata))
    scores, indices = entry.index.search(q_emb, k)
    retrieval_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    results: List[Dict[str, Any]] = []
    for rank, (idx, score) in enumerate(zip(indices[0], scores[0]), start=1):
        idx_int = int(idx)
        score_val = float(score)
        if 0 <= idx_int < len(entry.metadata) and score_val >= min_score:
            meta = entry.metadata[idx_int]
            results.append(
                {
                    "rank": rank,
                    "document_id": meta.document_id,
                    "filename": meta.filename,
                    "chunk_index": meta.chunk_index,
                    "score": round(score_val, 4),
                    "retrieval_ms": retrieval_ms,
                    "text": meta.text,
                }
            )
    return results
