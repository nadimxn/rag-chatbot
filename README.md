# Bangla and English PDF RAG Chatbot

Upload PDF files and ask questions about them in Bangla or English. Answers come with page citations.

**Try it:** https://nadimxn.github.io/rag-chatbot/

That version (`docs/`) runs entirely in your browser, so it needs no server. It has the same interface and
the same agent, with the smaller `multilingual-e5-small` model for search. Without a language model it
quotes the document. Written answers and agent mode need your own Groq key or the proxy described below.

## Features

* Semantic search with `multilingual-e5-large` embeddings and Chroma
* Answers from any OpenAI compatible LLM API, with sources you can open
* Tool calling agent that remembers the chat, written without an agent framework and limited to 4 tool rounds
* Chat interface with a source viewer, light and dark themes, and a mobile layout
* Exact word and phrase counting, which retrieval alone cannot do reliably
* Request log for agent mode: latency, tokens and tools used, never the question or document text
* Separate data for each visitor in public demo mode
* Unit tests and a Docker smoke test in GitHub Actions

## How it works

```
PDF > pypdf > chunks > embeddings > Chroma

Ask:    question > embedding > top 4 chunks > LLM > answer with sources
Agent:  question > LLM picks tools (search_documents, count_phrase) > answer with tool trace
Count:  phrase > full page text > exact count per page
```

## Quick start

You need [uv](https://docs.astral.sh/uv/).

```powershell
uv venv -p 3.12
uv pip install -r requirements.txt
Copy-Item .env.example .env
uv run python serve.py
```

Open http://127.0.0.1:8000. The first run downloads the embedding model (about 2.24 GB).
Fill in `.env` to get written answers. Without it the app shows the matching passages only.

## Try it

Upload `samples/handbook.pdf`, a made up student handbook.

| Where | Type this | Expected |
|:-|:-|:-|
| Chat | ফাইনাল পরীক্ষা দিতে কত শতাংশ উপস্থিতি লাগবে? | 80 percent, page 2 |
| Chat | When should I submit my internship report? | two weeks after it ends, page 5 |
| Word count | internship | 2 times, page 5 |

## Evaluation

These are small hand written test sets. They compare choices and catch regressions, and do not measure general accuracy.

**Embedding models**, 12 Bangla and 12 English questions over 12 short English passages
(`uv run python -m evaluation.compare_models MODEL`):

| Model | Size | Bangla top 1 | Bangla top 4 | English top 1 |
|:-|:-|:-|:-|:-|
| paraphrase-multilingual-MiniLM-L12-v2 | 0.22 GB | 9/12 | 11/12 | 12/12 |
| paraphrase-multilingual-mpnet-base-v2 | 1.0 GB | 9/12 | 12/12 | 12/12 |
| **multilingual-e5-large** (Python app) | 2.24 GB | 12/12 | 12/12 | 12/12 |
| **multilingual-e5-small**, 8 bit (browser version) | 0.12 GB | 12/12 | 12/12 | 11/12 |

The browser version was measured in the browser with the same questions and passages.

**Agent**, 6 questions about the sample handbook with `openai/gpt-oss-20b` on Groq
(`uv run python -m evaluation.agent_eval`): expected tool 6/6, expected value in the answer 6/6.

## Tests

```powershell
uv run python -m unittest discover -s tests -t .
node tests/proxy_test.mjs
uv run python -m rag.monitoring
```

The last command prints a summary of the agent request log.

## Docker

```powershell
docker build -t rag-chatbot .
docker run -p 7860:7860 -e LLM_BASE_URL -e LLM_MODEL -e LLM_API_KEY rag-chatbot
```

The three `-e` options pass the settings from your shell into the container. Then open http://127.0.0.1:7860.

## Written answers on the public page

A web page cannot keep a key secret, so `proxy/` holds a small Cloudflare Worker that does. It chooses the model
and the instructions itself, only accepts requests from the page, and allows each visitor 30 requests a day.
If the limit is reached or the proxy fails, the page quotes the document instead.

```powershell
cd proxy
npx.cmd wrangler login
npx.cmd wrangler deploy
npx.cmd wrangler secret put GROQ_API_KEY
```

Then put the address that `deploy` prints in `PROXY` in `docs/backend.js`.

## Project layout

```
app.py            web API
serve.py          starts the server
rag/              chunking, search, LLM calls, agent, counting, monitoring
static/           web page
docs/             the version that runs in the browser (GitHub Pages)
proxy/            Cloudflare Worker that keeps the key for docs/ secret
evaluation/       retrieval, agent and embedding model checks
tests/            unit tests and smoke test
samples/          demo PDF
```

## Limits

* Text inside images and scanned pages is not read
* A public demo uses the owner's LLM quota, and uploads stay on the server until it restarts
