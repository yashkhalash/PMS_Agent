import streamlit as st
from backend.config import settings
from backend.rag import RAGEngine
from backend.pms_client import PMSClient

st.set_page_config(page_title="Nyusoft Employee AI", page_icon="🤖", layout="wide")

@st.cache_resource
def get_rag():
    return RAGEngine()

rag = get_rag()

st.title("🤖 Employee Policy Assistant")
st.caption("RAG + Playwright • Internal PMS knowledge assistant")

with st.sidebar:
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

if "messages" not in st.session_state:
    st.session_state.messages = []

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m.get("sources"):
            st.caption("Sources: " + ", ".join(m["sources"]))

question = st.chat_input("Ask about company policies, leave, attendance, HR rules...")

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching policy knowledge..."):
            answer, sources = rag.answer(question)
        st.markdown(answer)
        if sources:
            st.caption("Sources: " + ", ".join(sources))
    st.session_state.messages.append({
        "role": "assistant", "content": answer, "sources": sources
    })
