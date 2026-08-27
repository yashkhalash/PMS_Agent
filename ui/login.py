import html
import importlib

import streamlit as st
import streamlit.components.v1 as components

from backend.config import (
    clear_remembered_username,
    load_remembered_username,
    save_remembered_username,
)
import backend.pms_client as pms_client_mod
from ui.styles import CORE_VALUES_HTML, inject_login_css

# Always use the latest Playwright login code (Streamlit can keep a stale import).
importlib.reload(pms_client_mod)
PMSClient = pms_client_mod.PMSClient


def render_login():
    inject_login_css()

    remembered = load_remembered_username()
    if "remember_me" not in st.session_state:
        st.session_state.remember_me = bool(remembered)
    if "login_pass_show" not in st.session_state:
        st.session_state.login_pass_show = False

    left, right = st.columns([1.15, 0.9], gap="large")

    with left:
        components.html(CORE_VALUES_HTML, height=610, scrolling=False)

    with right:
        with st.container(border=True):
            st.markdown('<p class="login-title">Login</p>', unsafe_allow_html=True)

            show = st.session_state.login_pass_show
            with st.form("pms_login_form", clear_on_submit=False):
                username = st.text_input(
                    "User Name",
                    value=remembered,
                    autocomplete="username",
                    help="Any real PMS account, e.g. harsh.nyusoft",
                )
                password = st.text_input(
                    "Password",
                    type="default" if show else "password",
                    autocomplete="current-password",
                    help="Password for the PMS user above (not from .env)",
                )
                remember = st.checkbox(
                    "Remember me",
                    value=bool(st.session_state.remember_me),
                )

                error = st.session_state.get("login_error")
                if error:
                    st.markdown(
                        f'<div class="login-error">{html.escape(str(error))}</div>',
                        unsafe_allow_html=True,
                    )

                submitted = st.form_submit_button(
                    "LOGIN",
                    type="primary",
                    use_container_width=True,
                )

            _, eye_r = st.columns([10, 2])
            with eye_r:
                label = "Hide password" if show else "Show password"
                if st.button(
                    ("🙈 " if show else "👁 ") + label,
                    key="login_eye_btn",
                    type="tertiary",
                    use_container_width=True,
                ):
                    st.session_state.login_pass_show = not show
                    st.rerun()

            if submitted:
                _submit_login(username, password, remember)


def _submit_login(username: str, password: str, remember: bool):
    username = (username or "").strip()
    password = password or ""
    st.session_state.remember_me = remember

    if not username or not password:
        st.session_state.login_error = "Enter user name and password."
        st.rerun()

    with st.spinner(f"Signing in to PMS as {username}..."):
        try:
            # Credentials come only from this form — never .env PMS_USERNAME/PASSWORD.
            client = PMSClient(username=username, password=password)
            profile = client.login_and_load_employee()
        except Exception as exc:
            st.session_state.login_error = str(exc)
            st.rerun()

    st.session_state.messages = []
    st.session_state.authenticated = True
    st.session_state.pms_username = username
    st.session_state.pms_password = password
    st.session_state.profile = profile
    st.session_state.login_error = ""
    if remember:
        save_remembered_username(username)
    else:
        clear_remembered_username()
    st.rerun()
