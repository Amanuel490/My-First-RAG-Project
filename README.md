# ASTU Study Companion

A grounded study assistant for ASTU course materials built with FastAPI, LlamaIndex, Qdrant, Google GenAI, and Streamlit. Every answer is generated strictly from your indexed lecture notes and textbooks, complete with relevance scores, snippets, and page citations.

## Features

- Grounded Q&A: Answers questions using only your uploaded study documents—no outside hallucinated facts.
- Source Citations: Displays matched files, page numbers, relevance percentages, and text excerpts for every answer.
- Multi-Format Ingestion: Supports .pdf, .docx, .txt, and .md files (up to 25 MB each), with automatic replacement when re-uploading an updated file of the same name.
- Persistent Local Storage: Uses an embedded local Qdrant vector database (./qdrant_db) and saves chat sessions (./history) automatically.

## Project Structure

A-S-C/
├── src/
│   ├── api.py          # FastAPI backend (/health, /ask, /upload)
│   ├── rag.py          # LlamaIndex + Qdrant ingestion, retrieval, and synthesis
│   └── ui.py           # Streamlit chat interface with file upload & chat history
├── data/               # Study materials directory (auto-indexed on first run)
├── qdrant_db/          # Local Qdrant vector store (created automatically)
├── history/            # Saved user chat sessions (created automatically)
├── .env.example        # Environment variable template
├── pyproject.toml      # Project dependencies and metadata
└── uv.lock             # Locked dependency versions
## Prerequisites

- Python (version specified in .python-version)
- **uv** package manager (or pip with a virtual environment)
- A Google GenAI API key

## 1. Environment Setup

Create your .env file from the template:

Copy-Item .env.example .env
Open `.env` and add your Google GenAI API key (plus any optional overrides):

GOOGLE_API_KEY=your_google_genai_api_key_here

# Optional configuration
DATA_DIR=./data
QDRANT_PATH=./qdrant_db
HISTORY_DIR=./history
LLM_MODEL=gemini-3-flash-preview
EMBED_MODEL=gemini-embedding-001
TOP_K=5
MIN_SCORE=0.55
API_URL=[http://127.0.0.1:8000](http://127.0.0.1:8000)
## 2. Install Dependencies

Run from the project root directory using uv:

uv sync
## 3. Run the Application

Run all commands from the project root so relative paths (./data, ./qdrant_db, ./history) and src.* imports resolve properly. Open two terminals side by side:

### Terminal 1 — Start the FastAPI Backend

uv run uvicorn src.api:app --host 127.0.0.1 --port 8000 --reload
Verify the server is live by visiting http://127.0.0.1:8000/health ({"status":"ok"}).

### Terminal 2 — Start the Streamlit UI

uv run streamlit run src/ui.py
Open the local URL shown in the terminal (default: http://localhost:8501).

### Optional — Terminal CLI Mode

To query your indexed documents directly from the command line without starting the web servers:

uv run python -m src.rag
## 4. Adding Study Materials

- Via the Web UI: Click the attachment icon inside the chat input box to upload .pdf, .docx, .txt, or .md files (max 25 MB).
- **Via the data/ Folder:** Place documents in ./data before starting the backend; bootstrap_index() indexes them automatically on first startup.

> Note: Scanned PDFs without selectable text require OCR before they can be indexed.

## Troubleshooting

- **Can't reach the study service:** Ensure Terminal 1 is running uvicorn src.api:app --port 8000 and API_URL in .env matches.
- **502 error when asking a question:** Verify that GOOGLE_API_KEY is set correctly in .env.
- No matching information found: Keep questions under 500 characters or lower MIN_SCORE in .env (default 0.55).
