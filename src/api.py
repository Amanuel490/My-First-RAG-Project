import logging
from typing import Literal, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src import study
from src.rag import (
    MAX_QUESTION_LENGTH,
    MAX_UPLOAD_BYTES,
    ask_question,
    ingest_uploaded_file,
    list_documents,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("astu.api")

app = FastAPI(title="ASTU Study Companion API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to your UI origin(s) in production
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    question: str = Field(..., max_length=MAX_QUESTION_LENGTH * 4)


class QuizRequest(BaseModel):
    topic: str = Field("", max_length=200)
    file: Optional[str] = Field(None, max_length=255)
    num_questions: int = Field(5, ge=1, le=15)
    difficulty: Literal["Easy", "Medium", "Hard"] = "Medium"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    try:
        return ask_question(req.question)
    except Exception:
        log.exception("Question failed")
        raise HTTPException(
            status_code=502,
            detail="The answer could not be generated. Check the API key and try again.",
        )


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is too large (25 MB maximum).")
    try:
        # Indexing (and OCR for scans) is blocking work: keep it off the event loop.
        result = await run_in_threadpool(
            ingest_uploaded_file, file.filename or "uploaded_file", content
        )
        return {"message": "File indexed successfully", **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        log.exception("Indexing failed")
        raise HTTPException(status_code=500, detail="Failed to index the file.")


@app.get("/documents")
def documents():
    try:
        return {"documents": list_documents()}
    except Exception:
        log.exception("Listing documents failed")
        raise HTTPException(status_code=500, detail="Could not read the study materials.")


@app.post("/quiz")
def quiz(req: QuizRequest):
    try:
        return {"questions": study.generate_quiz(req.topic, req.file, req.num_questions, req.difficulty)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        log.exception("Quiz failed")
        raise HTTPException(status_code=502, detail="The quiz could not be generated. Please try again.")