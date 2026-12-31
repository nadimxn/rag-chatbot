---
title: Bangla-English PDF RAG Chatbot
sdk: docker
app_port: 7860
---

# RAG chatbot

Ask questions about your PDF files and get answers with page citations.

```
PDF -> pypdf -> chunks -> multilingual embeddings -> Chroma
question -> embedding -> top 4 chunks -> LLM -> answer + sources
agent mode: question -> LLM picks tools (search_documents, count_phrase) -> answer + tool trace
```

## Features

- Bangla and English questions over PDF files, with page citations
- Tool-calling agent, written without an agent framework, bounded to 4 tool rounds
- Exact word and phrase counting, which retrieval alone cannot do reliably
- Request log with latency, token use and tools called (no question or document text):
  `uv run python -m rag.monitoring`
- Retries when the LLM API is rate limited
- Unit tests and a Docker smoke test in GitHub Actions

## Demo

Upload `samples/handbook.pdf` (a made-up student handbook), then try:

| Box | Type this | Expected |
|---|---|---|
| Ask | ফাইনাল পরীক্ষা দিতে কত শতাংশ উপস্থিতি লাগবে? | 80 percent, page 2 |
| Ask | When should I submit my internship report? | two weeks after it ends, page 5 |
| Count | internship | 2 times, page 5 |

## Docker

```powershell
docker build -t rag-chatbot .
docker run -p 7860:7860 --env-file .env rag-chatbot
```

Then open http://127.0.0.1:7860. The image includes the 2.24 GB embedding model, so the first build is slow.

## Hugging Face Spaces

1. Creating a Docker Space needs a paid plan (PRO for personal accounts):
   https://huggingface.co/docs/hub/spaces-overview
2. Create a Space with the Docker SDK and push this folder. `.gitignore` keeps `.env` and `data/` out.
3. In the Space settings add `LLM_BASE_URL` and `LLM_MODEL` as variables and `LLM_API_KEY` as a secret.

The image sets `PUBLIC_DEMO=1`, so each browser tab only sees its own uploads. Files are stored on
the server until it restarts, and questions use your LLM key's quota. Do not upload private documents.

## Run

```powershell
uv venv --python 3.12
uv pip install -r requirements.txt
Copy-Item .env.example .env
uv run uvicorn app:app --reload
```

The Count box gives the exact number of times a word or phrase appears, page by page.
Retrieval only sees a few passages, so counting reads the full page text instead.
Text inside images is not read.

Open http://127.0.0.1:8000. Without LLM settings in `.env`, the app shows the retrieved passages only.

## Test and evaluate

```powershell
uv run python -m unittest discover -s tests -t .
uv run python evaluate.py questions.json
```

## Agent evaluation

`uv run python evaluate_agent.py` asks 6 questions (English and Bangla) about the sample handbook.
With `openai/gpt-oss-20b` on Groq it chose the expected tool 6/6 times and the answer contained the
expected value 6/6 times. This is a small smoke test, not a measure of general accuracy.

## Embedding model comparison

12 Bangla and 12 English questions over 12 short English passages
(`benchmarks/compare_models.py`). A small hand-written set, only for comparing models.

| Model | Size | Bangla top-1 | Bangla top-4 | English top-1 |
|---|---|---|---|---|
| paraphrase-multilingual-MiniLM-L12-v2 | 0.22 GB | 9/12 | 11/12 | 12/12 |
| paraphrase-multilingual-mpnet-base-v2 | 1.0 GB | 9/12 | 12/12 | 12/12 |
| **multilingual-e5-large** (used) | 2.24 GB | 12/12 | 12/12 | 12/12 |

e5-large is the slowest of the last two: 3.1 s against 0.7 s for mpnet to embed the 36 test texts.
