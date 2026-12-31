"""PDF ingestion and vector search with Chroma and a multilingual embedding model."""

import hashlib
import io
import json
import os
from functools import lru_cache
from pathlib import Path

import chromadb
from fastembed import TextEmbedding
from huggingface_hub import hf_hub_download
from pypdf import PdfReader

from .chunking import chunk_text
from .counting import count_phrase

EMBED_MODEL = "intfloat/multilingual-e5-large"
PAGES_DIR = Path("data/pages")  # full page text, used for exact counting
MODEL_REPO = "Qdrant/multilingual-e5-large-onnx"
MODEL_FILES = [
    "model.onnx",
    "model.onnx_data",
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
]


@lru_cache
def _model() -> TextEmbedding:
    # Fetch each file by name: listing the repository is rate limited (HTTP 429)
    # for anonymous users much sooner than downloading files is.
    paths = [hf_hub_download(MODEL_REPO, name) for name in MODEL_FILES]
    return TextEmbedding(EMBED_MODEL, specific_model_path=os.path.dirname(paths[0]))


@lru_cache
def _client():
    return chromadb.PersistentClient(path="data/chroma")


def _collection(session: str):
    """An empty session is the single local user; otherwise each visitor is separate."""
    name = f"docs_e5_large_{session}" if session else "docs_e5_large"
    return _client().get_or_create_collection(name, metadata={"hnsw:space": "cosine"})


def _embed(texts: list[str], kind: str) -> list[list[float]]:
    # E5 models expect every input to start with "query: " or "passage: ".
    return [vector.tolist() for vector in _model().embed([f"{kind}: {t}" for t in texts])]


def add_pdf(name: str, content: bytes, session: str = "") -> int:
    """Index a PDF and return the number of chunks stored."""
    doc_id = hashlib.sha256(content).hexdigest()[:16]
    ids, texts, metas, pages = [], [], [], []
    for page_no, page in enumerate(PdfReader(io.BytesIO(content)).pages, start=1):
        pages.append(page.extract_text() or "")
        for i, chunk in enumerate(chunk_text(pages[-1])):
            ids.append(f"{doc_id}-{page_no}-{i}")
            texts.append(chunk)
            metas.append({"source": name, "page": page_no})
    if texts:
        _collection(session).upsert(ids=ids, documents=texts, metadatas=metas, embeddings=_embed(texts, "passage"))
        folder = PAGES_DIR / session
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{doc_id}.json").write_text(
            json.dumps({"source": name, "pages": pages}), encoding="utf-8"
        )
    return len(texts)


def search(question: str, k: int = 4, session: str = "") -> list[dict]:
    result = _collection(session).query(query_embeddings=_embed([question], "query"), n_results=k)
    return [
        {"text": text, "source": meta["source"], "page": meta["page"], "score": round(1 - dist, 3)}
        for text, meta, dist in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
    ]


def count_word(phrase: str, session: str = "") -> dict:
    """Count a word or phrase in every page of every indexed PDF."""
    files, counted = [], set()
    for path in sorted((PAGES_DIR / session).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        counted.add(path.stem)
        per_page = [
            {"page": number, "count": count}
            for number, text in enumerate(doc["pages"], start=1)
            if (count := count_phrase(text, phrase))
        ]
        files.append(
            {"source": doc["source"], "total": sum(p["count"] for p in per_page), "pages": per_page}
        )
    # PDFs indexed before page text was saved cannot be counted until uploaded again.
    stored = _collection(session).get(include=["metadatas"])
    missing = sorted(
        {
            meta["source"]
            for chunk_id, meta in zip(stored["ids"], stored["metadatas"])
            if chunk_id.split("-")[0] not in counted
        }
    )
    return {"files": files, "missing": missing}


def list_documents(session: str = "") -> list[dict]:
    """Indexed PDFs with their page counts (None if it must be uploaded again)."""
    documents, known = [], set()
    for path in sorted((PAGES_DIR / session).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        known.add(path.stem)
        documents.append({"id": path.stem, "source": doc["source"], "pages": len(doc["pages"])})
    stored = _collection(session).get(include=["metadatas"])
    older = {
        chunk_id.split("-")[0]: meta["source"]
        for chunk_id, meta in zip(stored["ids"], stored["metadatas"])
        if chunk_id.split("-")[0] not in known
    }
    return documents + [{"id": i, "source": name, "pages": None} for i, name in older.items()]


def remove_document(doc_id: str, session: str = "") -> None:
    collection = _collection(session)
    ids = [i for i in collection.get(include=[])["ids"] if i.split("-")[0] == doc_id]
    if ids:
        collection.delete(ids=ids)
    (PAGES_DIR / session / f"{doc_id}.json").unlink(missing_ok=True)
