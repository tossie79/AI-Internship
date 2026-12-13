"""Week 2 RAG UI — ingest + retrieve + ask against the FastAPI service (local or live).

Run this page:
  streamlit run rag_page.py
  RAG_API_URL=https://YOUR-SERVICE.onrender.com streamlit run rag_page.py

The live URL comes from RAG_API_URL or the sidebar — never commit it (the repo is public).
"""

import json
import os

import httpx
import streamlit as st


def call_api(base_url: str, path: str, payload: dict) -> tuple[int, dict | str]:
    # Render free tier cold-starts in 30-60 s, so be generous with the timeout.
    try:
        response = httpx.post(f"{base_url.rstrip('/')}{path}", json=payload, timeout=120.0)
        try:
            return response.status_code, response.json()
        except json.JSONDecodeError:
            return response.status_code, response.text
    except httpx.ConnectError:
        return 0, {"error": f"Cannot reach {base_url} — is the API running?"}
    except httpx.HTTPError as exc:
        return 0, {"error": str(exc)}


def show_error(status: int, data: dict | str) -> None:
    st.error(f"HTTP {status}" if status else "Request failed")
    st.json(data) if isinstance(data, dict) else st.code(data)


def show_chunks(chunks: list[dict], cited: set[str] | None = None) -> None:
    for chunk in chunks:
        mark = " ✅ cited" if cited and chunk["chunk_id"] in cited else ""
        with st.expander(f"`{chunk['chunk_id']}` — score {chunk['score']:.3f}{mark}"):
            st.write(chunk["text"])


st.set_page_config(page_title="Week 2 RAG", layout="wide")
st.title("Week 2 — Document-grounded `/ask`")
st.caption("Ingest text → test retrieval → ask. FastAPI is the source of truth; this page only calls it.")

base_url = st.sidebar.text_input("API base URL", os.getenv("RAG_API_URL", "http://127.0.0.1:8000"))
model = st.sidebar.selectbox("model", ["gpt-4o-mini", "gpt-4o"])
top_k = st.sidebar.slider("top_k", 1, 10, 4)
doc_filter = st.sidebar.text_input("Filter by document_id (optional)").strip() or None
st.sidebar.caption("First request after idle can take ~60 s while Render wakes up.")

ingest_tab, retrieve_tab, ask_tab = st.tabs(["1 · Ingest", "2 · Retrieve (no LLM)", "3 · Ask"])

with ingest_tab:
    uploaded = st.file_uploader("Upload .txt / .md (or paste below)", type=["txt", "md"])
    default_id = uploaded.name.rsplit(".", 1)[0] if uploaded else ""
    document_id = st.text_input("document_id", default_id, placeholder="handbook")
    text = st.text_area(
        "Document text",
        uploaded.getvalue().decode("utf-8") if uploaded else "",
        height=260,
    )
    if st.button("Ingest", type="primary", disabled=not (document_id and text.strip())):
        with st.spinner("Chunking, embedding, upserting…"):
            status, data = call_api(base_url, "/ingest", {"text": text, "document_id": document_id})
        if status == 200:
            st.success(f"Upserted {data['chunks_upserted']} chunks for `{data['document_id']}`")
            c1, c2, c3 = st.columns(3)
            c1.metric("Embedding tokens", data["tokens_used"])
            c2.metric("Latency", f"{data['latency_ms']} ms")
            c3.metric("Cost", f"${data['cost_usd']:.6f}")
            st.code("\n".join(data["chunk_ids"]))
        else:
            show_error(status, data)

with retrieve_tab:
    st.markdown("Retrieval only — question in, top-k chunks + cosine scores out. No LLM call.")
    r_question = st.text_input("Question", key="r_q", placeholder="What is the remote work policy?")
    if st.button("Retrieve", type="primary", disabled=not r_question.strip()):
        payload = {"question": r_question, "top_k": top_k, "document_id": doc_filter}
        with st.spinner("Searching…"):
            status, data = call_api(base_url, "/retrieve", payload)
        if status == 200:
            st.caption(f"{len(data['chunks'])} chunks · {data['latency_ms']} ms")
            show_chunks(data["chunks"])
        else:
            show_error(status, data)

with ask_tab:
    a_question = st.text_input("Question", key="a_q", placeholder="What is the remote work policy?")
    if st.button("Ask", type="primary", disabled=not a_question.strip()):
        payload = {"question": a_question, "top_k": top_k, "model": model, "document_id": doc_filter}
        with st.spinner("Retrieving and generating…"):
            status, data = call_api(base_url, "/ask", payload)
        if status == 200:
            answer = data["answer"]
            if answer["refused"]:
                st.warning(answer["answer"])
            else:
                st.success(answer["answer"])
                st.markdown("**Citations**")
                st.code("\n".join(answer["citations"]) or "(none)", language=None)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Tokens", data["tokens_used"])
            c2.metric("Latency", f"{data['latency_ms']} ms")
            c3.metric("Cost", f"${data['cost_usd']:.6f}")
            c4.metric("Confidence", f"{answer['confidence']:.2f}")
            st.markdown("**Retrieved chunks**")
            show_chunks(data["retrieved"], set(answer["citations"]))
            with st.expander("Raw JSON"):
                st.json(data)
        else:
            show_error(status, data)
