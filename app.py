import os
import re
import time
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from rag import agent, counting, llm, monitoring, store

load_dotenv()
app = FastAPI(title="RAG chatbot")
MAX_BYTES = 20 * 1024 * 1024


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Phrase(BaseModel):
    phrase: str = Field(min_length=1, max_length=100)


def session_id(x_session_id: Annotated[str, Header()] = "") -> str:
    """With PUBLIC_DEMO=1 every browser tab only sees the PDFs it uploaded itself."""
    if os.getenv("PUBLIC_DEMO") != "1":
        return ""
    if not re.fullmatch(r"[0-9a-f]{32}", x_session_id):
        raise HTTPException(400, "Missing session id, reload the page")
    return x_session_id


Session = Annotated[str, Depends(session_id)]


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/documents")
def documents(session: Session):
    return {"documents": store.list_documents(session)}


@app.post("/upload")
def upload(file: UploadFile, session: Session):
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "PDF is larger than 20 MB")
    if not content.startswith(b"%PDF"):
        raise HTTPException(400, "Only PDF files are supported")
    chunks = store.add_pdf(file.filename or "document.pdf", content, session)
    if not chunks:
        raise HTTPException(400, "No text found (a scanned PDF needs OCR)")
    return {"file": file.filename, "chunks": chunks}


@app.post("/ask")
def ask(body: Question, session: Session):
    passages = store.search(body.question, session=session)
    try:
        reply = llm.answer(body.question, passages)
    except Exception as error:
        raise HTTPException(502, f"LLM request failed: {type(error).__name__}")
    return {"answer": reply, "sources": passages}


@app.post("/agent")
def run_agent(body: Question, session: Session):
    if not llm.configured():
        raise HTTPException(400, "Agent mode needs an LLM (see .env.example)")
    start = time.perf_counter()
    try:
        result = agent.run(
            body.question,
            llm.chat,
            lambda query: store.search(query, session=session),
            lambda phrase: store.count_word(phrase, session),
        )
    except Exception as error:
        monitoring.record(mode="agent", ok=False, latency_ms=round((time.perf_counter() - start) * 1000))
        raise HTTPException(502, f"LLM request failed: {type(error).__name__}")
    latency = round((time.perf_counter() - start) * 1000)
    tools = [step["tool"] for step in result["steps"]]
    monitoring.record(mode="agent", ok=True, latency_ms=latency, tokens=result["tokens"], tools=tools)
    return {**result, "latency_ms": latency}


@app.post("/count")
def count(body: Phrase, session: Session):
    if not counting.words(body.phrase):
        raise HTTPException(400, "Type at least one word")
    return store.count_word(body.phrase, session)
