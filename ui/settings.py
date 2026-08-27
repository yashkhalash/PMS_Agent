import streamlit as st

from backend.config import Settings, load_settings, save_settings
from ui.styles import password_input


def render_settings():
    st.title("Settings")
    st.caption("Stored globally in `data/app_settings.json` — not in `.env`.")

    cfg = load_settings()

    if "settings_llm_key" not in st.session_state:
        st.session_state.settings_llm_key = cfg.LLM_API_KEY
    if "settings_model" not in st.session_state:
        st.session_state.settings_model = cfg.LLM_MODEL
    if "settings_base_url" not in st.session_state:
        st.session_state.settings_base_url = cfg.LLM_BASE_URL
    if "settings_chroma" not in st.session_state:
        st.session_state.settings_chroma = cfg.CHROMA_PATH
    if "settings_collection" not in st.session_state:
        st.session_state.settings_collection = cfg.COLLECTION_NAME
    if "settings_pms_url" not in st.session_state:
        st.session_state.settings_pms_url = cfg.PMS_POLICY_URL

    st.subheader("LLM")
    password_input("LLM API Key", key="settings_llm_key")
    st.text_input("LLM Model", key="settings_model")
    st.text_input("LLM Base URL", key="settings_base_url")

    st.subheader("Vector store")
    st.text_input("Chroma path", key="settings_chroma")
    st.text_input("Collection name", key="settings_collection")

    st.subheader("PMS")
    st.text_input("PMS policy URL", key="settings_pms_url")

    if st.button("Save settings", type="primary"):
        updated = Settings(
            PMS_POLICY_URL=(st.session_state.settings_pms_url or "").strip()
            or cfg.PMS_POLICY_URL,
            LLM_API_KEY=(st.session_state.settings_llm_key or "").strip(),
            LLM_MODEL=(st.session_state.settings_model or "").strip() or cfg.LLM_MODEL,
            LLM_BASE_URL=(st.session_state.settings_base_url or "").strip()
            or cfg.LLM_BASE_URL,
            CHROMA_PATH=(st.session_state.settings_chroma or "").strip()
            or cfg.CHROMA_PATH,
            COLLECTION_NAME=(st.session_state.settings_collection or "").strip()
            or cfg.COLLECTION_NAME,
        )
        save_settings(updated)
        st.cache_resource.clear()
        st.success("Settings saved globally.")
        st.rerun()
