# Week 1 — `/ask` Demo (5 stages)

Build a typed LLM endpoint step by step. Each stage is a standalone FastAPI app you can run and compare.

## Setup

```bash
cp .env.example .env          # OPENAI_API_KEY=sk-...
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Demo stages

| Stage | File | What you learn |
|-------|------|----------------|
| 1 | `serve_stage1.py` | Bare `/ask` — string answer + `tokens_used` |
| 2 | `serve_stage2.py` | Structured output via Pydantic + `completions.parse` |
| 3 | `serve_stage3.py` | Validation guardrail + retry (`force_bad` demo knob) |
| 4 | `serve_stage4.py` | Per-request `model` override + `latency_ms` |
| 5 | `serve_stage5.py` / `main.py` | Full system + `cost_usd` readout |

Run one stage at a time (only one server on port 8000):

```bash
uvicorn serve_stage1:app --host 127.0.0.1 --port 8000 --reload
# or the full system:
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

## Streamlit demo runner

Interactive UI for all five stages:

```bash
streamlit run demo_page.py
```

Open http://localhost:8501. Set **API base URL** to `http://127.0.0.1:8000` and start the matching stage server in another terminal.

## Test with curl

```bash
curl -s -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is RAG in one sentence?"}'
```

Stage 5 example (model + cost):

```bash
curl -s -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is chunking?", "model": "gpt-4o-mini"}'
```

## Smoke-test all stages

Requires `.venv` and a valid `OPENAI_API_KEY`:

```bash
python test_all_stages.py
```

## Week 2 — RAG on the same `/ask`

The Session 1 service is extended in place: retrieval now runs in front of the `/ask` handler.

| Endpoint | What it does |
|----------|--------------|
| `POST /ingest` | `text` + `document_id` → overlapping chunks (800 chars, 150 overlap) → `text-embedding-3-small` → Pinecone upsert with metadata. Re-ingesting a `document_id` replaces its chunks. |
| `POST /retrieve` | Retrieval only, no LLM: question → top-k chunks + cosine scores. |
| `POST /ask` | Retrieve → context-only grounding prompt → structured answer with `citations` (chunk IDs) and `refused`. Below a 0.25 score it refuses without calling the LLM. Optional `top_k`, `document_id` filter. |

Add `PINECONE_API_KEY` to `.env` locally **and** to Render → Environment. The `week2-rag` index
(1536 dims, cosine, serverless aws/us-east-1) is created on first use.

```bash
# Ingest a folder of .txt/.md docs (document_id = file name)
python ingest_folder.py path/to/northwind-docs --base-url http://127.0.0.1:8000

# Retrieval only
curl -s -X POST http://127.0.0.1:8000/retrieve -H "Content-Type: application/json" \
  -d '{"question": "What is the remote work policy?", "top_k": 3}'

# Grounded ask
curl -s -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
  -d '{"question": "What is the remote work policy?", "model": "gpt-4o-mini"}'
```

Streamlit UI (ingest / retrieve / ask). Pass the live URL by env var — never commit it, the repo is public:

```bash
RAG_API_URL=https://YOUR-SERVICE.onrender.com streamlit run rag_page.py
```

## Project layout

```
week-1/
├── main.py              # Full system (stages 1–5) + Week 2 /ingest, /retrieve, RAG /ask
├── rag.py               # Week 2: chunking, embeddings, Pinecone upsert/query
├── ingest_folder.py     # Week 2: batch ingest a folder via /ingest
├── rag_page.py          # Week 2: Streamlit UI for ingest + ask
├── serve_stage1.py … serve_stage5.py
├── demo_page.py         # Streamlit test UI (Week 1 stages)
├── test_all_stages.py   # Automated stage smoke tests
├── requirements.txt
├── .env.example
└── .gitignore
```
