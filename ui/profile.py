import html

import streamlit as st

from backend.config import load_settings
from backend.pms_client import PMSClient


def render_profile():
    st.title("Profile")
    st.caption("Employee data loaded from Nyusoft PMS")

    profile = st.session_state.get("profile") or {}
    fields = profile.get("fields") or {}
    display_name = profile.get("display_name") or st.session_state.get("pms_username", "")
    leave_balance = profile.get("leave_balance") or ""
    photo_bytes = profile.get("photo_bytes")

    top_l, top_r = st.columns([3, 1])
    with top_r:
        if st.button("🔄 Refresh from PMS", use_container_width=True):
            _refresh_profile()

    head_l, head_r = st.columns([1, 4])
    with head_l:
        if photo_bytes:
            st.image(photo_bytes, width=120)
        else:
            st.markdown(
                '<div class="profile-card" style="text-align:center;font-size:2.4rem;">👤</div>',
                unsafe_allow_html=True,
            )
    with head_r:
        st.subheader(display_name)
        st.write("PMS user:", st.session_state.get("pms_username", ""))
        if profile.get("profile_url"):
            st.caption(profile["profile_url"])

    if leave_balance:
        st.markdown("#### Leave balance")
        st.info(leave_balance)

    st.markdown("#### Profile details")
    if not fields:
        st.warning("No profile fields were found. Click **Refresh from PMS** to try again.")
        return

    items = list(fields.items())
    cols = st.columns(2)
    for i, (label, value) in enumerate(items):
        with cols[i % 2]:
            st.markdown(
                f'<div class="field-card"><div class="field-label">{html.escape(str(label))}</div>'
                f'<div class="field-value">{html.escape(str(value))}</div></div>',
                unsafe_allow_html=True,
            )


def _refresh_profile():
    cfg = load_settings()
    with st.spinner("Loading profile from PMS..."):
        try:
            client = PMSClient(
                username=st.session_state.pms_username,
                password=st.session_state.pms_password,
                base_url=cfg.PMS_POLICY_URL,
            )
            st.session_state.profile = client.login_and_load_employee()
            st.success("Profile updated.")
        except Exception as exc:
            st.error(f"Could not load profile: {exc}")
            return
    st.rerun()
