"""Week 2 RAG layer — chunk, embed, upsert, retrieve. Sits in front of the Session 1 /ask handler."""

import os

from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec

# Lock the embedding model early: ingest and query must produce the same vector dimensions.
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIM = 1536
EMBEDDING_PRICE_PER_1K = 0.00002  # USD per 1K tokens (OpenAI list price).

INDEX_NAME = os.getenv("PINECONE_INDEX", "week2-rag")
CHUNK_SIZE = 800  # characters
CHUNK_OVERLAP = 150  # characters shared between neighbouring chunks

_openai: OpenAI | None = None
_index = None


def get_openai() -> OpenAI:
    global _openai
    if _openai is None:
        _openai = OpenAI()
    return _openai


def get_index():
    """Connect lazily (and create the index on first use) so the app boots without Pinecone."""

    global _index
    if _index is None:
        pc = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
        if not pc.has_index(INDEX_NAME):
            pc.create_index(
                name=INDEX_NAME,
                dimension=EMBEDDING_DIM,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1"),
            )
        _index = pc.Index(INDEX_NAME)
    return _index


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Fixed-size character windows with overlap, cut at the nicest boundary in the back half."""

    text = text.strip()
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # Prefer paragraph > line > sentence > word breaks so chunks stay readable.
            for sep in ("\n\n", "\n", ". ", " "):
                cut = text.rfind(sep, start + chunk_size // 2, end)
                if cut != -1:
                    end = cut + len(sep)
                    break
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
        # Snap the overlap start forward to a word boundary.
        space = text.find(" ", start, end)
        if space != -1:
            start = space + 1
    return [c for c in chunks if c]


def embed(texts: list[str]) -> tuple[list[list[float]], int]:
    """Embed a batch of texts; returns vectors plus tokens billed."""

    response = get_openai().embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return [d.embedding for d in response.data], response.usage.total_tokens


def ingest_document(document_id: str, text: str, source: str | None = None) -> tuple[list[str], int]:
    """Chunk -> embed -> upsert. Re-ingesting a document_id replaces its old chunks."""

    chunks = chunk_text(text)
    if not chunks:
        return [], 0

    index = get_index()
    # Drop stale chunks first so a shorter re-ingest doesn't leave orphans behind.
    for page in index.list(prefix=f"{document_id}#"):
        index.delete(ids=[item.id for item in page.vectors])

    vectors, tokens = embed(chunks)
    chunk_ids = [f"{document_id}#chunk-{i}" for i in range(len(chunks))]
    records = [
        {
            "id": chunk_id,
            "values": vector,
            "metadata": {
                "document_id": document_id,
                "chunk_index": i,
                "source": source or document_id,
                "text": chunk,
            },
        }
        for i, (chunk_id, vector, chunk) in enumerate(zip(chunk_ids, vectors, chunks))
    ]
    index.upsert(vectors=records, batch_size=100, show_progress=False)
    return chunk_ids, tokens


def retrieve(question: str, top_k: int = 4, document_id: str | None = None) -> tuple[list[dict], int]:
    """Question in -> top-k chunks with cosine scores out. No LLM involved."""

    [vector], tokens = embed([question])
    result = get_index().query(
        vector=vector,
        top_k=top_k,
        include_metadata=True,
        filter={"document_id": {"$eq": document_id}} if document_id else None,
    )
    chunks = [
        {
            "chunk_id": match.id,
            "document_id": match.metadata["document_id"],
            "score": round(match.score, 4),
            "text": match.metadata["text"],
        }
        for match in result.matches
    ]
    return chunks, tokens
