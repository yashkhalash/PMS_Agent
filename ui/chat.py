import json
from pathlib import Path

import streamlit as st

from backend.config import Settings, load_settings
from backend.pms_client import PMSClient
from backend.rag import RAGEngine

HISTORY_FILE = Path("data/chat_history.json")
ICON_PATH = "assets/nyusoft_icon.png"


def _get_rag() -> RAGEngine:
    cfg = load_settings()
    return _cached_rag(
        cfg.CHROMA_PATH,
        cfg.COLLECTION_NAME,
        cfg.LLM_API_KEY,
        cfg.LLM_MODEL,
        cfg.LLM_BASE_URL,
    )


@st.cache_resource
def _cached_rag(chroma_path, collection_name, api_key, model, base_url):
    return RAGEngine(Settings(
        CHROMA_PATH=chroma_path,
        COLLECTION_NAME=collection_name,
        LLM_API_KEY=api_key,
        LLM_MODEL=model,
        LLM_BASE_URL=base_url,
    ))


def load_history():
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return []
    return []


def save_history(messages):
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(messages, indent=2))


def render_chat():
    rag = _get_rag()
    cfg = load_settings()
    avatar = ICON_PATH if Path(ICON_PATH).exists() else "💠"

    st.markdown('<p class="brand-word">nyusoft.</p>', unsafe_allow_html=True)
    st.title("Employee Policy Assistant")
    st.caption("RAG + Playwright • Internal PMS knowledge assistant")

    with st.sidebar:
        st.header("PMS Sync")
        st.write("PMS URL:", cfg.PMS_POLICY_URL)
        if st.button("🔄 Sync PMS Policies", use_container_width=True):
            with st.spinner("Opening PMS and extracting policy content..."):
                try:
                    client = PMSClient(
                        username=st.session_state.pms_username,
                        password=st.session_state.pms_password,
                        base_url=cfg.PMS_POLICY_URL,
                    )
                    docs = client.fetch_policy_pages()
                    count = rag.ingest_documents(docs)
                    st.success(f"Indexed {count} policy documents.")
                except Exception as e:
                    st.error(f"Sync failed: {e}")

        st.divider()
        st.header("Knowledge Base")
        st.write(f"Documents: {rag.count()}")
        if st.button("🗑️ Clear Knowledge Base", use_container_width=True):
            rag.clear()
            st.success("Knowledge base cleared.")

        st.divider()
        if st.button("🆕 New Chat", use_container_width=True):
            st.session_state.messages = []
            save_history([])
            st.rerun()

    if "messages" not in st.session_state:
        st.session_state.messages = load_history()

    for m in st.session_state.messages:
        msg_avatar = "🧑" if m["role"] == "user" else avatar
        with st.chat_message(m["role"], avatar=msg_avatar):
            st.markdown(m["content"])
            if m.get("sources"):
                with st.expander(f"📎 {len(m['sources'])} source(s)"):
                    for s in m["sources"]:
                        st.markdown(f"- {s}")

    question = st.chat_input("Ask about company policies, leave, attendance, HR rules...")

    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(question)

        history = [
            {"role": m["role"], "content": m["content"]}
            for m in st.session_state.messages[:-1]
            if m["role"] in ("user", "assistant")
        ]

        with st.chat_message("assistant", avatar=avatar):
            with st.spinner("Searching policy knowledge..."):
                chunks, sources = rag.stream_answer(question, history)
            answer = st.write_stream(chunks)
            if sources:
                with st.expander(f"📎 {len(sources)} source(s)"):
                    for s in sources:
                        st.markdown(f"- {s}")

        st.session_state.messages.append({
            "role": "assistant", "content": answer, "sources": sources
        })
        save_history(st.session_state.messages)
