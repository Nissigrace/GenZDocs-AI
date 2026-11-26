# GenZDocs AI — Personal AI Knowledge Assistant

A clean, ChatGPT-inspired personal AI knowledge assistant built strictly with **Python**, **FastAPI**, **HTML/CSS/JavaScript**, **Ollama (Gemma)**, **PostgreSQL**, **Sentence Transformers**, and **FAISS**.

---

## Core Architecture & Features

- **ChatGPT-Inspired Interface (`frontend/`)**: Charcoal/deep-navy dark & light themes, collapsible sidebar, conversation search & inline rename, starter prompts, markdown rendering with one-click code-block copy, copy/regenerate actions, drag-and-drop upload, and clickable **Document & Chunk Inspector** modal.
- **Inline Voice Input (No API Key)**: Browser Web Speech API dictation strictly inside the composer bar with live transcript preview, manual **Stop (`■`)** + automatic pause stop, and local Gemma phonetic/punctuation cleanup (`POST /api/chat/clean-transcript`).
- **Multi-Document RAG (`backend/services/doc_processor.py`, `rag_service.py`)**: Extracts text from `.pdf` (`PyMuPDF`), `.docx` (`python-docx`), and `.txt` files, chunks with overlap (`500` chars / `100` overlap), embeds with `all-MiniLM-L6-v2`, searches cosine similarity via FAISS `IndexFlatIP`, and displays verifiable chunk citations.
- **PostgreSQL Persistence (`backend/db/`)**: Parameterized `psycopg2` queries across `users`, `conversations`, `messages` (`references_json`), and `documents`.
- **Local Gemma LLM (`backend/services/ollama_service.py`)**: Token-by-token Server-Sent Events (SSE) streaming via local Ollama (`gemma3:4b`), with explicit error handling when Ollama is offline.

---

## Project Structure

```text
GenZDocs-AI/
├── backend/
│   ├── __init__.py
│   ├── config.py                  # Environment configuration (OLLAMA_URL, GEMMA_MODEL, DATABASE_URL)
│   ├── main.py                    # FastAPI app, startup PostgreSQL init, CORS & static frontend
│   ├── schemas.py                 # Pydantic request & response schemas
│   ├── db/
│   │   ├── connection.py          # psycopg2 PostgreSQL connection, status check & schema init
│   │   ├── models.sql             # PostgreSQL schema (users, conversations, messages, documents)
│   │   └── repository.py          # Parameterized SQL queries for conversations, messages & docs
│   ├── routes/
│   │   ├── health.py              # GET /api/health (Ollama + PostgreSQL readiness)
│   │   ├── users.py               # GET/PATCH /api/users/me
│   │   ├── conversations.py       # CRUD, search, rename & clear endpoints
│   │   ├── documents.py           # Upload, list, inspect & delete PDF/DOCX/TXT endpoints
│   │   └── chat.py                # /api/chat/stream, /api/chat, /regenerate, /clean-transcript
│   └── services/
│       ├── ollama_service.py      # Streaming/non-streaming Gemma client, RAG grounding & voice cleanup
│       ├── doc_processor.py       # PyMuPDF / python-docx / UTF-8 text extraction & chunking
│       └── rag_service.py         # Sentence Transformers (all-MiniLM-L6-v2) + per-user FAISS index
├── frontend/
│   ├── index.html                 # ChatGPT-inspired UI with Documents, Preview Modal, Voice & Settings
│   ├── styles.css                 # Charcoal, deep navy & subtle purple theme + inline voice bar
│   └── app.js                     # Streaming SSE fetch, PostgreSQL CRUD, RAG inspector & Web Speech voice
├── .env.example
├── .gitignore
└── requirements.txt
```

---

## How to Run Locally (Mac & Windows)

### 1. Prerequisites
- **Python 3.10+**
- **[Ollama](https://ollama.com/)** running locally, with Gemma pulled once:
  ```bash
  ollama pull gemma3:4b
  ```
  *(On lower-RAM laptops, set `GEMMA_MODEL=gemma2:2b` in `.env`.)*
- **PostgreSQL 16+** running locally with database `genzdocs`:
  - **macOS (Homebrew)**: `brew services start postgresql@16 && createdb genzdocs` *(uses your macOS username by default)*.
  - **Windows / Custom credentials**: copy `.env.example` to `.env` and set `DATABASE_URL=postgresql://postgres:<password>@localhost:5432/genzdocs`.

### 2. Install Python Dependencies
```bash
pip install -r requirements.txt
```

### 3. Start the Backend Server (Run in Terminal)
Run this command in your terminal inside the `GenZDocs-AI` folder (not a clickable link—keep this terminal open while using the app):
```bash
python3 -m uvicorn backend.main:app --reload --port 8000
```

### 4. Open the Web App in Your Browser
Once the terminal prints `Application startup complete`, open **`http://127.0.0.1:8000`** in **Chrome**, **Edge**, or **Safari**!
*(Interactive Swagger API docs: `http://127.0.0.1:8000/docs`. No paid/external API keys are required.)*
