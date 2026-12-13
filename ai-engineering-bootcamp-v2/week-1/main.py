"""Week 1 live demo — five stages in one file, built up live in class.

Week 2 extends it in place: POST /ingest + POST /retrieve, and /ask now answers only from ingested docs.
"""

import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

import rag

# Load .env from this folder so the key is found regardless of shell working directory.
_ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(_ENV_PATH)

# Reuse one client so TLS handshakes are not repeated on every request.
app = FastAPI()
client = OpenAI()  # Reads OPENAI_API_KEY from the environment; never hardcode keys.

# Stage 4 default — strong general model; swap at request time for the live demo.
DEFAULT_MODEL = "gpt-4o"

# Stage 5 — per-1K-token input/output USD (derived from OpenAI list prices).
MODEL_PRICES_PER_1K: dict[str, tuple[float, float]] = {
    "gpt-4o": (0.0025, 0.01),
    "gpt-4o-mini": (0.00015, 0.0006),
    "o3-mini": (0.0011, 0.0044),
}

# Week 2 — chunks scoring below this cosine similarity are treated as "not in the docs".
MIN_RETRIEVAL_SCORE = 0.25
REFUSAL_TEXT = "I don't know — the ingested documents don't contain the answer to that question."

GROUNDING_PROMPT = """You answer questions using ONLY the context chunks below.
Rules:
- Use only facts stated in the context. Never use outside knowledge.
- Cite every chunk you used by its exact chunk_id in `citations`.
- If the context does not contain the answer, set refused=true, citations=[], and answer exactly:
  "{refusal}"

Context:
{context}"""


class Answer(BaseModel):
    """Structured model output — this is what turns a chatbot into a component."""

    answer: str
    confidence: float = Field(ge=0.0, le=1.0)
    sources_needed: bool
    citations: list[str]  # Week 2 — chunk IDs the answer is grounded in.
    refused: bool  # Week 2 — true when the docs don't contain the answer.


class AskRequest(BaseModel):
    """Typed request body so bad input is rejected before we spend tokens."""

    question: str
    force_bad: bool = False  # Stage 3 demo knob — first attempt breaks schema on purpose.
    model: str | None = None  # Stage 4 — optional override to swap models live.
    top_k: int = Field(default=4, ge=1, le=10)  # Week 2 — chunks to retrieve.
    document_id: str | None = None  # Week 2 — optional metadata filter.


class RetrievedChunk(BaseModel):
    chunk_id: str
    document_id: str
    score: float
    text: str


class AskResponse(BaseModel):
    """Typed response so callers always get the same shape back."""

    answer: Answer
    tokens_used: int
    model: str
    latency_ms: int
    cost_usd: float
    retrieved: list[RetrievedChunk] = []  # Week 2 — what the answer was grounded on.


class IngestRequest(BaseModel):
    text: str = Field(min_length=1)
    # '#' is reserved as the chunk-ID separator, so keep IDs simple.
    document_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")
    source: str | None = None


class IngestResponse(BaseModel):
    document_id: str
    chunks_upserted: int
    chunk_ids: list[str]
    embedding_model: str
    tokens_used: int
    latency_ms: int
    cost_usd: float


class RetrieveRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=4, ge=1, le=10)
    document_id: str | None = None


class RetrieveResponse(BaseModel):
    question: str
    chunks: list[RetrievedChunk]
    embedding_model: str
    latency_ms: int


def compute_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Turn real usage into dollars — same prompt, different model, different cost."""

    prices = MODEL_PRICES_PER_1K.get(model, MODEL_PRICES_PER_1K[DEFAULT_MODEL])
    input_per_1k, output_per_1k = prices
    return (prompt_tokens / 1000 * input_per_1k) + (completion_tokens / 1000 * output_per_1k)


def call_model_structured(messages: list[dict], model: str) -> tuple[Answer, int, int, int]:
    """
    Stage 2 center: OpenAI structured output forces exactly the Answer schema.
    Returns parsed answer plus token counts from billing metadata.
    """

    completion = client.chat.completions.parse(
        model=model,
        messages=messages,
        response_format=Answer,
    )

    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise ValueError("Model returned no parseable structured output")

    usage = completion.usage
    total = usage.total_tokens if usage else 0
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0
    return parsed, total, prompt_tokens, completion_tokens


def call_model_unsafe(messages: list[dict], model: str) -> tuple[Answer, int, int, int]:
    """
    Stage 3 demo path: free-form JSON call, then validate locally.
    The bad instruction makes confidence a string so Pydantic rejects it reliably.
    """

    completion = client.chat.completions.create(
        model=model,
        messages=messages[:-1]
        + [
            {
                "role": "user",
                "content": (
                    f"{messages[-1]['content']}\n\n"
                    "Reply with ONLY a JSON object using keys answer, confidence, sources_needed, "
                    "citations, refused. Set confidence to the string 'very high' (not a number)."
                ),
            }
        ],
    )

    raw = completion.choices[0].message.content or ""
    # Guardrail: refuse malformed output instead of passing it through to clients.
    answer = Answer.model_validate_json(raw)

    usage = completion.usage
    total = usage.total_tokens if usage else 0
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0
    return answer, total, prompt_tokens, completion_tokens


def build_grounded_messages(question: str, chunks: list[RetrievedChunk]) -> list[dict]:
    """Week 2: context-only prompt — every chunk is labelled with the ID the model must cite."""

    context = "\n\n".join(f"[chunk_id: {c.chunk_id}]\n{c.text}" for c in chunks)
    return [
        {"role": "system", "content": GROUNDING_PROMPT.format(refusal=REFUSAL_TEXT, context=context)},
        {"role": "user", "content": question},
    ]


def retrieve_or_503(question: str, top_k: int, document_id: str | None) -> tuple[list[RetrievedChunk], int]:
    """Vector store errors become a clean 503 instead of a stack trace."""

    try:
        chunks, tokens = rag.retrieve(question, top_k=top_k, document_id=document_id)
    except KeyError as exc:
        raise HTTPException(status_code=503, detail=f"Vector store not configured: missing {exc}")
    return [RetrievedChunk(**c) for c in chunks], tokens


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ingest")
def ingest(body: IngestRequest) -> IngestResponse:
    """Week 2: plain text + document_id -> overlapping chunks -> embeddings -> Pinecone upsert."""

    start = time.perf_counter()
    try:
        chunk_ids, tokens = rag.ingest_document(body.document_id, body.text, body.source)
    except KeyError as exc:
        raise HTTPException(status_code=503, detail=f"Vector store not configured: missing {exc}")

    return IngestResponse(
        document_id=body.document_id,
        chunks_upserted=len(chunk_ids),
        chunk_ids=chunk_ids,
        embedding_model=rag.EMBEDDING_MODEL,
        tokens_used=tokens,
        latency_ms=int((time.perf_counter() - start) * 1000),
        cost_usd=round(tokens / 1000 * rag.EMBEDDING_PRICE_PER_1K, 8),
    )


@app.post("/retrieve")
def retrieve(body: RetrieveRequest) -> RetrieveResponse:
    """Week 2 debug route: test retrieval alone — top-k chunks + scores, no LLM."""

    start = time.perf_counter()
    chunks, _ = retrieve_or_503(body.question, body.top_k, body.document_id)
    return RetrieveResponse(
        question=body.question,
        chunks=chunks,
        embedding_model=rag.EMBEDDING_MODEL,
        latency_ms=int((time.perf_counter() - start) * 1000),
    )


@app.post("/ask")
def ask(body: AskRequest) -> AskResponse:
    """Retrieve -> ground -> generate, with structured output, guardrails, and cost visibility."""

    model = body.model or DEFAULT_MODEL
    last_error: str | None = None

    # Week 2: retrieval runs in front of the Session 1 handler.
    retrieval_start = time.perf_counter()
    retrieved, embed_tokens = retrieve_or_503(body.question, body.top_k, body.document_id)
    embed_cost = embed_tokens / 1000 * rag.EMBEDDING_PRICE_PER_1K
    relevant = [c for c in retrieved if c.score >= MIN_RETRIEVAL_SCORE]

    # Nothing relevant came back — refuse without spending LLM tokens.
    if not relevant:
        return AskResponse(
            answer=Answer(
                answer=REFUSAL_TEXT,
                confidence=1.0,
                sources_needed=True,
                citations=[],
                refused=True,
            ),
            tokens_used=embed_tokens,
            model=model,
            latency_ms=int((time.perf_counter() - retrieval_start) * 1000),
            cost_usd=round(embed_cost, 6),
            retrieved=retrieved,
        )

    messages = build_grounded_messages(body.question, relevant)

    # Stage 3: one retry keeps the logic legible while still protecting callers.
    for attempt in range(2):
        try:
            # First attempt with force_bad uses the unsafe path; retry uses structured output.
            use_bad_path = body.force_bad and attempt == 0
            if use_bad_path:
                answer, tokens_used, prompt_tokens, completion_tokens = call_model_unsafe(
                    messages, model
                )
            else:
                answer, tokens_used, prompt_tokens, completion_tokens = call_model_structured(
                    messages, model
                )

            # Guardrail: only keep citations that point at chunks we actually retrieved.
            valid_ids = {c.chunk_id for c in relevant}
            answer.citations = [] if answer.refused else [c for c in answer.citations if c in valid_ids]

            latency_ms = int((time.perf_counter() - retrieval_start) * 1000)
            cost_usd = compute_cost_usd(model, prompt_tokens, completion_tokens) + embed_cost

            return AskResponse(
                answer=answer,
                tokens_used=tokens_used + embed_tokens,
                model=model,
                latency_ms=latency_ms,
                cost_usd=round(cost_usd, 6),
                retrieved=retrieved,
            )
        except (ValidationError, ValueError) as exc:
            last_error = str(exc)
            continue

    # Clean failure — never leak a half-parsed response to the client.
    raise HTTPException(
        status_code=502,
        detail=f"Model response failed schema validation after retry: {last_error}",
    )
