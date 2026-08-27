import json
from pathlib import Path
import streamlit as st
from backend.config import settings
from backend.rag import RAGEngine
from backend.pms_client import PMSClient

LOGO_PATH = "assets/nyusoft_logo.png"       # full wordmark, for header/sidebar
ICON_PATH = "assets/nyusoft_icon.png"       # square badge, for favicon/chat avatar
HISTORY_FILE = Path("data/chat_history.json")

st.set_page_config(page_title="Nyusoft Employee AI", page_icon=ICON_PATH, layout="wide")

st.logo(LOGO_PATH, icon_image=ICON_PATH)

@st.cache_resource
def get_rag():
    return RAGEngine()

rag = get_rag()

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

col_logo, col_title = st.columns([1, 5])
with col_logo:
    st.image(LOGO_PATH)
with col_title:
    st.title("Employee Policy Assistant")
    st.caption("RAG + Playwright • Internal PMS knowledge assistant")

with st.sidebar:
    st.image(LOGO_PATH)
    st.header("PMS Sync")
    st.write("PMS URL:", settings.PMS_POLICY_URL)
    if st.button("🔄 Sync PMS Policies", use_container_width=True):
        with st.spinner("Opening PMS and extracting policy content..."):
            try:
                client = PMSClient()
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

# --- render prior turns (persists across reloads/restarts) ---
for m in st.session_state.messages:
    avatar = "🧑" if m["role"] == "user" else ICON_PATH
    with st.chat_message(m["role"], avatar=avatar):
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

    # Short-term memory: prior turns only, formatted for the LLM.
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.messages[:-1]
        if m["role"] in ("user", "assistant")
    ]

    with st.chat_message("assistant", avatar=ICON_PATH):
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
