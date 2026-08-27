import streamlit as st

LOGIN_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: Inter, "Segoe UI", sans-serif; }

#MainMenu, footer, .stDeployButton { visibility: hidden; }
header[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"] { display: none !important; }
section[data-testid="stSidebar"] { display: none !important; }
[data-testid="collapsedControl"] { display: none !important; }

.stApp { background: #F3F4F6 !important; }
.block-container {
  padding: 1.25rem 2rem 2rem 2rem !important;
  max-width: 1180px !important;
}
[data-testid="stHorizontalBlock"] { align-items: center; }

div[data-testid="stVerticalBlockBorderWrapper"] {
  background: #fff !important;
  border: none !important;
  border-radius: 10px !important;
  box-shadow: 0 10px 36px rgba(30, 64, 100, 0.12) !important;
  padding: 1.35rem 1.1rem 1.1rem 1.1rem !important;
  max-width: 420px;
  margin: 0 auto;
}

.login-title {
  text-align: center;
  color: #2B88C4;
  font-size: 1.85rem;
  font-weight: 700;
  margin: 0 0 1.4rem 0;
  font-family: Inter, "Segoe UI", sans-serif;
}

div[data-testid="stTextInput"] label p {
  font-size: 0.82rem !important;
  color: #6B7280 !important;
  font-weight: 500 !important;
}
div[data-testid="stTextInput"] input {
  background: #E8F4FC !important;
  border: 1px solid #D3E7F5 !important;
  border-radius: 6px !important;
  min-height: 42px !important;
  color: #1F2937 !important;
}
/* Hide Streamlit's built-in password reveal so only our eye button shows */
div[data-testid="stTextInput"] button[kind="icon"],
div[data-testid="stTextInput"] [data-testid="stTextInputShowPasswordIcon"],
div[data-testid="stTextInput"] [title="Show password"],
div[data-testid="stTextInput"] [title="Hide password"] {
  display: none !important;
}
div[data-testid="stCheckbox"] label p {
  color: #6B7280 !important;
  font-size: 0.9rem !important;
}
button[kind="primary"],
button[data-testid="baseButton-primary"] {
  background: #2B88C4 !important;
  color: #fff !important;
  border: none !important;
  border-radius: 6px !important;
  font-weight: 700 !important;
  letter-spacing: 0.14em !important;
  min-height: 44px !important;
  width: 100% !important;
}
button[kind="tertiary"],
button[data-testid="baseButton-tertiary"] {
  color: #4B5563 !important;
  font-size: 1.15rem !important;
  min-width: 2.4rem !important;
}
.login-error {
  color: #B91C1C;
  background: #FEF2F2;
  border: 1px solid #FECACA;
  border-radius: 8px;
  padding: 0.65rem 0.8rem;
  font-size: 0.88rem;
  margin: 0.4rem 0 0.8rem 0;
}
</style>
"""

APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"] { font-family: Inter, "Segoe UI", sans-serif; }
.stApp { background: #F7F9FC; }
.profile-card, .field-card {
  background: #fff;
  border: 1px solid #E5EEF6;
  border-radius: 12px;
  padding: 1rem 1.1rem;
  margin-bottom: 0.75rem;
  box-shadow: 0 2px 10px rgba(30, 64, 100, 0.05);
}
.field-label { color: #6B7280; font-size: 0.78rem; font-weight: 600; letter-spacing: 0.02em; }
.field-value { color: #111827; font-size: 0.98rem; margin-top: 0.2rem; word-break: break-word; }
.brand-word { color: #2B88C4; font-weight: 700; font-size: 1.35rem; margin: 0; }
</style>
"""

CORE_VALUES_HTML = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  html, body {
    margin: 0; padding: 0; background: #F3F4F6;
    font-family: Inter, "Segoe UI", sans-serif;
    overflow: hidden;
  }
  .scene { position: relative; width: 560px; height: 600px; margin: 0 auto; }
  .center {
    position: absolute; left: 28px; top: 150px;
    width: 250px; height: 250px;
    background: #fff;
    border-radius: 28px;
    transform: rotate(45deg);
    box-shadow: 0 10px 30px rgba(0,0,0,0.08);
    display: flex; align-items: center; justify-content: center;
  }
  .center-inner {
    transform: rotate(-45deg);
    text-align: center; width: 210px;
  }
  .chevs { color: #2BBBAD; font-size: 18px; line-height: 12px; letter-spacing: -2px; }
  .logo { color: #2B88C4; font-size: 34px; font-weight: 700; margin: 6px 0 2px; }
  .tag { color: #222; font-size: 10px; letter-spacing: 0.2px; margin-bottom: 8px; }
  .core { color: #6B7280; font-weight: 800; font-size: 13px; letter-spacing: 0.08em; margin-top: 10px; }
  svg.wires { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
  .sat {
    position: absolute; width: 118px; height: 118px;
    border-radius: 18px; transform: rotate(45deg);
    box-shadow: 0 8px 18px rgba(0,0,0,0.12);
    overflow: hidden;
  }
  .sat .inner {
    position: relative;
    transform: rotate(-45deg);
    width: 118px; height: 118px;
    display: flex; flex-direction: column; align-items: center; justify-content: flex-start;
    padding-top: 18px;
  }
  .sat .icon { font-size: 22px; filter: grayscale(1) brightness(0.25); }
  .sat .label {
    position: absolute; left: 50%; bottom: 10px; transform: translateX(-50%) rotate(0deg);
    width: 100%; text-align: center;
    color: #fff; font-size: 11px; font-weight: 700; line-height: 1.15;
    text-shadow: 0 1px 2px rgba(0,0,0,0.25);
  }
  .s1 { left: 268px; top: 28px; background: linear-gradient(#fff 46%, #43d39a 46%, #2bb7a8 100%); }
  .s2 { left: 368px; top: 118px; background: linear-gradient(#fff 46%, #f06292 46%, #ec407a 100%); }
  .s3 { left: 402px; top: 248px; background: linear-gradient(#fff 46%, #64b5f6 46%, #42a5f5 100%); }
  .s4 { left: 338px; top: 378px; background: linear-gradient(#fff 46%, #ffb74d 46%, #ffa726 100%); }
  .s5 { left: 198px; top: 448px; background: linear-gradient(#fff 46%, #ab47bc 46%, #8e24aa 100%); }
</style>
</head>
<body>
<div class="scene">
  <svg class="wires" viewBox="0 0 560 600">
    <path d="M250 220 C 300 160, 310 120, 330 90" stroke="#C5CDD6" stroke-width="1.4" fill="none"/>
    <path d="M270 240 C 330 200, 380 180, 420 180" stroke="#C5CDD6" stroke-width="1.4" fill="none"/>
    <path d="M275 275 C 340 275, 400 290, 455 305" stroke="#C5CDD6" stroke-width="1.4" fill="none"/>
    <path d="M255 320 C 310 360, 360 400, 400 430" stroke="#C5CDD6" stroke-width="1.4" fill="none"/>
    <path d="M210 360 C 230 420, 250 470, 260 500" stroke="#C5CDD6" stroke-width="1.4" fill="none"/>
  </svg>
  <div class="center">
    <div class="center-inner">
      <div class="chevs">︿<br/>︿</div>
      <div class="logo">nyusoft.</div>
      <div class="tag">— Services driven by technology —</div>
      <div class="chevs">﹀<br/>﹀</div>
      <div class="core">CORE VALUES</div>
    </div>
  </div>
  <div class="sat s1"><div class="inner"><div class="icon">🛡️</div><div class="label">Authenticity</div></div></div>
  <div class="sat s2"><div class="inner"><div class="icon">⚖️</div><div class="label">Integrity</div></div></div>
  <div class="sat s3"><div class="inner"><div class="icon">🕒</div><div class="label">Reliability</div></div></div>
  <div class="sat s4"><div class="inner"><div class="icon">🌱</div><div class="label">Being of Service</div></div></div>
  <div class="sat s5"><div class="inner"><div class="icon">💡</div><div class="label">Innovation &amp; Creation</div></div></div>
</div>
</body>
</html>
"""


def inject_login_css():
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)


def inject_app_css():
    st.markdown(APP_CSS, unsafe_allow_html=True)


def password_input(label: str, key: str, default: str = "") -> str:
    show_key = f"{key}_show"
    if show_key not in st.session_state:
        st.session_state[show_key] = False
    if key not in st.session_state:
        st.session_state[key] = default

    cols = st.columns([12, 1], vertical_alignment="bottom")
    with cols[0]:
        st.text_input(
            label,
            type="default" if st.session_state[show_key] else "password",
            key=key,
        )
    with cols[1]:
        shown = st.session_state[show_key]
        icon = "🙈" if shown else "👁"
        help_text = "Hide password" if shown else "Show password"
        if st.button(icon, key=f"{key}_eye", type="tertiary", help=help_text):
            st.session_state[show_key] = not shown
            st.rerun()
    return st.session_state.get(key, "")
