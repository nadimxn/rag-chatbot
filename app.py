import mimetypes
import os
import re
import time
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Path, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag import agent, counting, llm, monitoring, store

load_dotenv()
mimetypes.add_type("text/javascript", ".js")  # Windows may have another type registered
app = FastAPI(title="RAG chatbot")
MAX_BYTES = 20 * 1024 * 1024


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class AgentQuestion(Question):
    history: list[Turn] = Field(default=[], max_length=8)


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


@app.get("/documents")
def documents(session: Session):
    return {"documents": store.list_documents(session), "llm": llm.configured()}


@app.delete("/documents/{doc_id}")
def remove_document(doc_id: Annotated[str, Path(pattern="^[0-9a-f]{16}$")], session: Session):
    store.remove_document(doc_id, session)
    return {"removed": doc_id}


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
def run_agent(body: AgentQuestion, session: Session):
    if not llm.configured():
        raise HTTPException(400, "Agent mode needs an LLM (see .env.example)")
    start = time.perf_counter()
    try:
        result = agent.run(
            body.question,
            llm.chat,
            lambda query: store.search(query, session=session),
            lambda phrase: store.count_word(phrase, session),
            [turn.model_dump() for turn in body.history],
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


# Last, so that the routes above win.
app.mount("/", StaticFiles(directory="static", html=True))
