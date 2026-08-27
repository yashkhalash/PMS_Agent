import os
from pathlib import Path

# Fix Cursor sandbox Playwright path before any browser automation.
_ms = Path.home() / ".cache" / "ms-playwright"
_ms.mkdir(parents=True, exist_ok=True)
_cur = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
if not _cur or "cursor-sandbox-cache" in _cur or not Path(_cur).exists():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_ms)

import streamlit as st

from backend.pms_client import ensure_chromium_installed
from ui.chat import render_chat
from ui.login import render_login
from ui.profile import render_profile
from ui.settings import render_settings
from ui.styles import inject_app_css

st.set_page_config(
    page_title="Nyusoft Employee AI",
    page_icon="💠",
    layout="wide",
)


@st.cache_resource(show_spinner="Preparing browser for PMS login…")
def _bootstrap_playwright():
    try:
        ensure_chromium_installed()
        return True
    except Exception as exc:
        # Don't block the UI from loading; login will retry install.
        print(f"[bootstrap] Playwright Chromium install deferred: {exc}")
        return False


_bootstrap_playwright()

if not st.session_state.get("authenticated"):
    render_login()
    st.stop()

inject_app_css()

with st.sidebar:
    st.markdown('<p class="brand-word">nyusoft.</p>', unsafe_allow_html=True)
    st.caption(st.session_state.get("pms_username", ""))
    if st.button("Logout", use_container_width=True):
        for key in (
            "authenticated",
            "pms_username",
            "pms_password",
            "profile",
            "login_pass",
            "login_error",
        ):
            st.session_state.pop(key, None)
        st.rerun()

pages = [
    st.Page(render_chat, title="Assistant", icon="💬", default=True),
    st.Page(render_profile, title="Profile", icon="👤"),
    st.Page(render_settings, title="Settings", icon="⚙️"),
]
st.navigation(pages).run()
