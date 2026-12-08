"""OCR for scanned PDFs and images, using Gemini vision (no extra software to install)."""
import io
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor

from google import genai
from google.genai import types

log = logging.getLogger("astu.ocr")

OCR_MODEL = os.getenv("OCR_MODEL", os.getenv("LLM_MODEL", "gemini-3-flash-preview"))
MIN_PAGE_CHARS = 25  # a PDF page with less text than this is treated as scanned
BATCH_PAGES = 5
WORKERS = 4
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}

_BASE = (
    "Transcribe all the text in this document exactly as written, in reading order. "
    "Keep headings, lists, formulas and tables as plain text. "
    "Output only the transcription, with no commentary."
)
_PROMPT_ONE = _BASE
_PROMPT_PAGES = _BASE + " Start every page with a line '=== PAGE n ===' where n counts from 1."

_client = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client()  # reads GOOGLE_API_KEY / GEMINI_API_KEY
    return _client


def _transcribe(data: bytes, mime: str, prompt: str) -> str:
    resp = _get_client().models.generate_content(
        model=OCR_MODEL,
        contents=[types.Part.from_bytes(data=data, mime_type=mime), prompt],
    )
    return (resp.text or "").strip()


def _pdf_bytes(path, indices: list[int]) -> bytes:
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(str(path))  # own reader per call: pypdf objects aren't thread-safe
    writer = PdfWriter()
    for i in indices:
        writer.add_page(reader.pages[i])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _one_page(path, i: int) -> str:
    text = _transcribe(_pdf_bytes(path, [i]), "application/pdf", _PROMPT_ONE)
    return re.sub(r"^=== PAGE \d+ ===[ \t]*\n?", "", text).strip()


def _ocr_batch(path, indices: list[int]) -> dict[int, str]:
    if len(indices) == 1:
        return {indices[0]: _one_page(path, indices[0])}
    text = _transcribe(_pdf_bytes(path, indices), "application/pdf", _PROMPT_PAGES)
    parts = re.split(r"^=== PAGE (\d+) ===[ \t]*$", text, flags=re.M)
    found = {int(parts[k]) - 1: parts[k + 1].strip() for k in range(1, len(parts) - 1, 2)}
    if sorted(found) == list(range(len(indices))):
        return {indices[k]: v for k, v in found.items()}
    log.warning("Page markers unreliable, re-reading %d pages one by one", len(indices))
    return {i: _one_page(path, i) for i in indices}


def pdf_page_count(path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(path)).pages)


def ocr_pdf_pages(path, indices: list[int]) -> dict[int, str]:
    """OCR the given 0-based page indices. Returns {page_index: text}."""
    batches = [indices[i : i + BATCH_PAGES] for i in range(0, len(indices), BATCH_PAGES)]
    out: dict[int, str] = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for result in pool.map(lambda b: _ocr_batch(path, b), batches):
            out.update(result)
    return out


def ocr_image(data: bytes, suffix: str) -> str:
    return _transcribe(data, IMAGE_MIME[suffix.lower()], _PROMPT_ONE)