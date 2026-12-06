# ASTU Study Companion (A-S-C)

A Retrieval-Augmented Generation (RAG) study assistant built to answer questions grounded in ASTU course notes, slides, and PDFs with source citations.

## Architecture
- **RAG Pipeline (`src/rag.py`)**: Uses LlamaIndex with `SentenceSplitter` (chunk size 800, overlap 150), local persistent Qdrant (`./qdrant_db`), Gemini embeddings (`gemini-embedding-001`), and `gemini-3-flash-preview` with a grounded prompt and similarity score filtering.
- **Backend (`src/api.py`)**: FastAPI service exposing `POST /ask` and `GET /health`.
- **Frontend (`src/ui.py`)**: Streamlit chat interface displaying answers alongside expandable source citations and similarity scores.

## Project Structure
text
A-S-C/
├── data/               # Place PDF, PPTX, or text study materials here
├── src/
│   ├── rag.py          # Ingestion, indexing, retrieval, and grounded QA
│   ├── api.py          # FastAPI backend
│   └── ui.py           # Streamlit UI
├── .env.example        # Environment variable template
├── pyproject.toml
└── README.md
.