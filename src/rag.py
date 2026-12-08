import json
import logging
import os
import random
import re
import threading
from pathlib import Path

import qdrant_client
from qdrant_client import models
from dotenv import load_dotenv
from llama_index.core import (
    Document,
    PromptTemplate,
    Settings,
    SimpleDirectoryReader,
    StorageContext,
    VectorStoreIndex,
)
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.vector_stores import MetadataFilter, MetadataFilters
from llama_index.core.response_synthesizers import ResponseMode, get_response_synthesizer
from llama_index.embeddings.google_genai import GoogleGenAIEmbedding
from llama_index.llms.google_genai import GoogleGenAI
from llama_index.vector_stores.qdrant import QdrantVectorStore

if __package__:  # imported as part of the src package (uvicorn / api.py)
    from . import ocr
else:  # run directly: python src/rag.py
    import ocr

load_dotenv()
log = logging.getLogger("astu.rag")

# --------------------------------------------------------------------------- #
# Configuration (override any of these through .env)
# --------------------------------------------------------------------------- #
DATA_DIR = Path(os.getenv("DATA_DIR", "./data"))
QDRANT_PATH = os.getenv("QDRANT_PATH", "./qdrant_db")
COLLECTION = "astu_docs"

LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3-flash-preview")
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")

TOP_K = int(os.getenv("TOP_K", "5"))
MIN_SCORE = float(os.getenv("MIN_SCORE", "0.55"))
MAX_QUESTION_LENGTH = 500
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg"}

NOT_FOUND = "I cannot find that information in the provided ASTU study materials."

# --------------------------------------------------------------------------- #
# Models, vector store, prompt
# --------------------------------------------------------------------------- #
Settings.llm = GoogleGenAI(model=LLM_MODEL)
Settings.embed_model = GoogleGenAIEmbedding(model_name=EMBED_MODEL)
Settings.node_parser = SentenceSplitter(chunk_size=800, chunk_overlap=150)

DATA_DIR.mkdir(parents=True, exist_ok=True)
client = qdrant_client.QdrantClient(path=QDRANT_PATH)
vector_store = QdrantVectorStore(client=client, collection_name=COLLECTION)
storage_context = StorageContext.from_defaults(vector_store=vector_store)

QA_PROMPT = PromptTemplate(
    "You are the ASTU Study Companion. Answer the student's question using ONLY "
    "the provided context below. Do not use outside knowledge.\n"
    "Write clearly and concisely. Use Markdown (short paragraphs, bullet points, "
    "bold for key terms) when it helps readability.\n"
    "If the answer is not explicitly contained in the context, respond with exactly:\n"
    f"\"{NOT_FOUND}\"\n\n"
    "Context:\n{context_str}\n\n"
    "Question: {query_str}\n"
    "Answer:"
)

# Reads from the vector store only; works even when the collection does not exist yet.
index = VectorStoreIndex.from_vector_store(vector_store, storage_context=storage_context)
synthesizer = get_response_synthesizer(
    response_mode=ResponseMode.COMPACT, text_qa_template=QA_PROMPT
)

# Local Qdrant is not safe for concurrent writers, so serialise ingestion.
_write_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _safe_filename(name: str) -> str:
    """Strip any path components and unsafe characters from an uploaded name."""
    base = Path(name or "").name
    base = re.sub(r"[^\w.\- ]", "_", base).strip(" .")
    return base or "uploaded_file"


def _delete_vectors(file_name: str) -> None:
    if not client.collection_exists(COLLECTION):
        return
    client.delete(
        collection_name=COLLECTION,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="file_name", match=models.MatchValue(value=file_name)
                    )
                ]
            )
        ),
    )


def _has_documents() -> bool:
    try:
        return client.collection_exists(COLLECTION) and client.count(COLLECTION).count > 0
    except Exception:
        log.exception("Could not inspect the vector store")
        return False


def _load_documents(path: Path) -> list[Document]:
    """Read a file; scanned PDF pages and images are OCR'd with Gemini vision."""
    ext = path.suffix.lower()
    if ext in ocr.IMAGE_MIME:
        text = ocr.ocr_image(path.read_bytes(), ext)
        return [Document(text=text, metadata={"file_name": path.name, "page_label": "1"})]

    docs = SimpleDirectoryReader(input_files=[str(path)]).load_data()
    if ext == ".pdf":
        try:
            # The PDF reader yields one document per page, in order.
            if len(docs) == ocr.pdf_page_count(path):
                blank = [i for i, d in enumerate(docs) if len((d.text or "").strip()) < ocr.MIN_PAGE_CHARS]
                if blank:
                    log.info("Running OCR on %d page(s) of %s", len(blank), path.name)
                    for i, text in ocr.ocr_pdf_pages(path, blank).items():
                        docs[i].text = text
        except Exception:
            log.exception("OCR failed for %s", path.name)
    return docs


def _index_files(paths: list[Path]) -> tuple[int, int]:
    """Parse (with OCR when needed), chunk and embed files. Returns (pages, chunks)."""
    documents = [d for p in paths for d in _load_documents(p)]
    documents = [d for d in documents if d.text and d.text.strip()]
    if not documents:
        raise ValueError(
            "No readable text found, even after OCR. Check that the scan is legible "
            "and that your API key is valid."
        )
    nodes = Settings.node_parser.get_nodes_from_documents(documents)
    index.insert_nodes(nodes)
    return len(documents), len(nodes)


def bootstrap_index() -> None:
    """On first start, index whatever is already inside ./data."""
    if _has_documents():
        log.info("Using existing Qdrant index")
        return
    files = [p for p in DATA_DIR.iterdir() if p.suffix.lower() in ALLOWED_EXTENSIONS]
    if not files:
        log.info("No documents yet - attach files in the UI or place them in %s", DATA_DIR)
        return
    log.info("Indexing %d document(s) from %s ...", len(files), DATA_DIR)
    for path in files:
        try:
            _index_files([path])
        except Exception:
            log.exception("Skipped %s", path.name)


def _node_text(payload: dict) -> str:
    content = payload.get("_node_content")
    if content:
        try:
            return json.loads(content).get("text", "")
        except (ValueError, AttributeError):
            pass
    return payload.get("text", "")


# --------------------------------------------------------------------------- #
# Library + study-material access (used by study.py and the API)
# --------------------------------------------------------------------------- #
def list_documents() -> list[dict]:
    if not client.collection_exists(COLLECTION):
        return []
    counts: dict[str, int] = {}
    offset = None
    while True:
        points, offset = client.scroll(
            COLLECTION, limit=256, offset=offset, with_payload=["file_name"], with_vectors=False
        )
        for p in points:
            name = (p.payload or {}).get("file_name")
            if name:
                counts[name] = counts.get(name, 0) + 1
        if offset is None:
            break
    docs = []
    for name, chunks in sorted(counts.items()):
        path = DATA_DIR / name
        docs.append({"file": name, "chunks": chunks, "size": path.stat().st_size if path.exists() else 0})
    return docs


def sample_chunks(topic: str | None = None, file_name: str | None = None, limit: int = 12) -> list[str]:
    """Chunks about `topic` (semantic search) or a random sample when no topic is given."""
    if not _has_documents():
        raise ValueError("No study materials are indexed yet.")
    file_name = _safe_filename(file_name) if file_name else None

    if topic and topic.strip():
        filters = None
        if file_name:
            filters = MetadataFilters(filters=[MetadataFilter(key="file_name", value=file_name)])
        retriever = index.as_retriever(similarity_top_k=limit, filters=filters)
        nodes = [n for n in retriever.retrieve(topic.strip()) if (n.score or 0.0) >= MIN_SCORE]
        if not nodes:
            raise ValueError("I couldn't find that topic in the study materials. Try different wording.")
        return [n.text for n in nodes]

    flt = None
    if file_name:
        flt = models.Filter(
            must=[models.FieldCondition(key="file_name", match=models.MatchValue(value=file_name))]
        )
    texts: list[str] = []
    offset = None
    while len(texts) < 2000:
        points, offset = client.scroll(
            COLLECTION, scroll_filter=flt, limit=256, offset=offset, with_payload=True, with_vectors=False
        )
        texts.extend(t for t in (_node_text(p.payload or {}) for p in points) if t.strip())
        if offset is None:
            break
    if not texts:
        raise ValueError("No text found for that selection.")
    random.shuffle(texts)
    return texts[:limit]


bootstrap_index()


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def ingest_uploaded_file(filename: str, content: bytes) -> dict:
    """Save an uploaded file into DATA_DIR and add it to the index."""
    name = _safe_filename(filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file type '{ext or 'unknown'}'. Allowed: {allowed}.")
    if not content:
        raise ValueError("The file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError(f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    path = DATA_DIR / name
    previous = path.read_bytes() if path.exists() else None

    with _write_lock:
        _delete_vectors(name)  # same name = replace, never duplicate
        path.write_bytes(content)
        try:
            pages, chunks = _index_files([path])
        except Exception:
            # Roll back so ./data and the index never disagree
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(previous)
                try:
                    _index_files([path])
                except Exception:
                    log.exception("Could not restore previous version of %s", name)
            raise

    return {"file": name, "pages": pages, "chunks": chunks, "replaced": previous is not None}


def ask_question(question: str, min_score: float = MIN_SCORE) -> dict:
    cleaned = question.strip()
    if not cleaned:
        return {"answer": "Please enter a question.", "sources": []}
    if len(cleaned) > MAX_QUESTION_LENGTH:
        return {
            "answer": f"Please keep your question under {MAX_QUESTION_LENGTH} characters.",
            "sources": [],
        }
    if not _has_documents():
        return {
            "answer": "No study materials are indexed yet. Attach a file using the attachment button in the message box.",
            "sources": [],
        }

    # Retrieve -> filter by relevance -> only then call the LLM (saves cost and
    # prevents answers built from weakly related text).
    nodes = index.as_retriever(similarity_top_k=TOP_K).retrieve(cleaned)
    nodes = [n for n in nodes if (n.score or 0.0) >= min_score]
    if not nodes:
        return {
            "answer": "I could not find closely matching information in the provided ASTU study materials.",
            "sources": [],
        }

    answer = str(synthesizer.synthesize(cleaned, nodes)).strip()

    # If the model itself says the context doesn't answer the question,
    # don't present unrelated passages as "sources".
    if NOT_FOUND.lower() in answer.lower() and len(answer) < len(NOT_FOUND) + 40:
        return {"answer": NOT_FOUND, "sources": []}

    # One entry per (file, page), keeping the best-scoring chunk.
    best: dict[tuple, dict] = {}
    for node in nodes:
        file = node.metadata.get("file_name", "Unknown")
        page = node.metadata.get("page_label", "N/A")
        score = round(node.score or 0.0, 3)
        text = " ".join(node.text.split())
        entry = {
            "file": file,
            "page": page,
            "score": score,
            "snippet": text[:250] + ("..." if len(text) > 250 else ""),
        }
        key = (file, page)
        if key not in best or score > best[key]["score"]:
            best[key] = entry

    sources = sorted(best.values(), key=lambda s: s["score"], reverse=True)
    return {"answer": answer, "sources": sources}


if __name__ == "__main__":
    while True:
        q = input("\nAsk ASTU Study Companion (or 'exit'): ")
        if q.lower() == "exit":
            break
        result = ask_question(q)
        print(f"\nAnswer:\n{result['answer']}")
        print("\nSources:")
        for s in result["sources"]:
            print(f"- {s['file']} (Page {s['page']}) | Score: {s['score']} | \"{s['snippet']}\"")