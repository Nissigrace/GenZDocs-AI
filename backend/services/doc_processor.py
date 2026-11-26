from __future__ import annotations

import io
import re
from typing import List, Tuple

import pymupdf
from docx import Document

ALLOWED_EXTENSIONS = (".pdf", ".docx", ".txt")
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


def extract_text(filename: str, contents: bytes) -> Tuple[str, str]:
    """Extract normalized plain text from PDF (PyMuPDF), DOCX (python-docx), or TXT."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        pages: List[str] = []
        with pymupdf.open(stream=contents, filetype="pdf") as pdf_doc:
            for page in pdf_doc:
                page_text = str(page.get_text()).strip()
                if page_text:
                    pages.append(page_text)
        return "\n".join(pages), "pdf"

    if lower.endswith(".docx"):
        doc = Document(io.BytesIO(contents))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs), "docx"

    if lower.endswith(".txt"):
        return contents.decode("utf-8", errors="replace"), "txt"

    raise ValueError("Unsupported format. Allowed types: PDF, DOCX, TXT.")


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
    """Split extracted text into overlapping chunks to preserve context across boundaries."""
    clean_text = re.sub(r"\s+", " ", text).strip()
    if not clean_text:
        return []

    chunks: List[str] = []
    start = 0
    total_len = len(clean_text)

    while start < total_len:
        end = min(start + chunk_size, total_len)
        chunk = clean_text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= total_len:
            break
        start += chunk_size - overlap
    return chunks
