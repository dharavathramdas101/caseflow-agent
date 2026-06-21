"""CaseFlow — shared auth helpers (role-based access, sidebar nav)."""
from __future__ import annotations

import streamlit as st

USERS: dict[str, dict] = {
    "admin":  {"password": "admin123",  "role": "admin",  "display": "Staff Dashboard"},
    "staff":  {"password": "staff123",  "role": "admin",  "display": "Attorney"},
    "client": {"password": "client123", "role": "client", "display": "Client Portal"},
}

# LinkedIn-blue theme CSS (shared; pages may add page-specific rules on top)
CSS = """<style>
#MainMenu,footer,header{visibility:hidden}[data-testid="stSidebarNav"]{display:none !important}
.stApp{background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E2E8F0;box-shadow:2px 0 16px rgba(0,0,0,0.06)}
section[data-testid="stSidebar"] *{color:#1B1F23 !important}
h1,h2,h3,h4{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important}
p,.stMarkdown p{color:#64748B}
div.stTextInput input,div.stTextArea textarea{background:#FFFFFF !important;color:#0F172A !important;border:1.5px solid #CBD5E1 !important;border-radius:9px !important;box-shadow:0 1px 2px rgba(0,0,0,0.04) !important}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div.stButton>button:focus{outline:none !important;box-shadow:0 2px 8px rgba(10,102,194,0.3) !important}
</style>"""


def check_auth(allowed_roles: list[str] | None = None) -> dict:
    """Return the logged-in user dict, or stop rendering with a message.

    If not logged in → shows login link and stops.
    If wrong role → shows access-denied and stops.
    """
    user = st.session_state.get("cf_user")
    if not user:
        st.warning("Please log in to access CaseFlow.")
        st.page_link("app.py", label="→ Go to Login")
        st.stop()
    if allowed_roles and user["role"] not in allowed_roles:
        st.error("⛔ Access denied — this page requires staff credentials.")
        st.markdown(
            '<div style="margin-top:12px">'
            '<a href="/" style="color:#0A66C2;font-size:0.88rem">← Back to login</a>'
            '</div>',
            unsafe_allow_html=True,
        )
        st.stop()
    return user


def render_brand_header(page_title: str = "", page_subtitle: str = "") -> None:
    """Render a premium CaseFlow branded top bar."""
    badges = (
        '<span style="background:#eff6ff;color:#1d4ed8;border:1px solid #bfdbfe;'
        'border-radius:9999px;padding:3px 11px;font-size:0.68rem;font-weight:700;'
        'letter-spacing:0.04em">LangGraph</span>'
        '<span style="background:#f0fdf4;color:#166534;border:1px solid #bbf7d0;'
        'border-radius:9999px;padding:3px 11px;font-size:0.68rem;font-weight:700;'
        'letter-spacing:0.04em">Postgres Checkpointer</span>'
        '<span style="background:#fefce8;color:#854d0e;border:1px solid #fde68a;'
        'border-radius:9999px;padding:3px 11px;font-size:0.68rem;font-weight:700;'
        'letter-spacing:0.04em">25/25 Eval</span>'
        '<span style="background:#ecfdf5;color:#065f46;border:1px solid #6ee7b7;'
        'border-radius:9999px;padding:3px 11px;font-size:0.68rem;font-weight:700;'
        'letter-spacing:0.04em">● Live</span>'
    )
    page_block = (
        f'<div style="height:36px;width:1px;background:#E2E8F0;margin:0 20px 0 4px;flex-shrink:0"></div>'
        f'<div style="flex-shrink:0">'
        f'<div style="font-size:0.65rem;color:#94A3B8;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:2px">Current page</div>'
        f'<div style="font-size:0.92rem;font-weight:700;color:#1E293B;line-height:1.2">{page_title}</div>'
        f'</div>'
        if page_title else ""
    )
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:0;'
        f'padding:14px 0 16px;margin-bottom:28px;'
        f'border-bottom:1px solid #E2E8F0;">'

        f'<!-- Logo badge -->'
        f'<div style="background:linear-gradient(135deg,#0A66C2 0%,#0052A3 100%);'
        f'border-radius:14px;width:56px;height:56px;display:flex;align-items:center;'
        f'justify-content:center;font-size:1.6rem;flex-shrink:0;'
        f'box-shadow:0 4px 14px rgba(10,102,194,0.35)">⚖️</div>'

        f'<!-- Brand text -->'
        f'<div style="margin-left:13px;flex-shrink:0">'
        f'<div style="font-size:1.75rem;font-weight:900;color:#0A66C2;'
        f'letter-spacing:-0.04em;line-height:1;font-family:system-ui,sans-serif">CaseFlow</div>'
        f'<div style="font-size:0.67rem;color:#64748B;margin-top:4px;letter-spacing:0.01em;'
        f'white-space:nowrap">Long-Running Legal Intake Agent &nbsp;·&nbsp; Crash-Safe State &nbsp;·&nbsp; Regression Gating</div>'
        f'</div>'

        f'{page_block}'

        f'<!-- Right badges -->'
        f'<div style="margin-left:auto;display:flex;gap:6px;align-items:center;flex-wrap:nowrap">'
        f'{badges}'
        f'</div>'

        f'</div>',
        unsafe_allow_html=True,
    )


def render_sidebar(user: dict) -> None:
    """Render role-appropriate sidebar navigation."""
    role = user["role"]
    display = user["display"]

    with st.sidebar:
        st.markdown("### ⚖️ CaseFlow")
        role_tag = "Staff" if role == "admin" else "Client"
        st.markdown(
            f"<p style='font-size:0.78rem;color:#0A66C2;margin-top:-8px'>"
            f"{role_tag} · {display}</p>",
            unsafe_allow_html=True,
        )
        st.markdown("---")

        if role == "admin":
            st.markdown(
                "<p style='color:#5E6670;font-size:0.7rem;text-transform:uppercase;"
                "letter-spacing:0.08em;margin:0 0 4px'>STAFF DASHBOARD</p>",
                unsafe_allow_html=True,
            )
            st.page_link("app.py",                  label="🏠 Overview")
            st.page_link("pages/01_pipeline.py",    label="📊 Pipeline")
            st.page_link("pages/02_escalations.py", label="⚠️ Escalations")
            st.page_link("pages/05_eval.py",        label="🧪 Eval Results")
            st.markdown(
                "<p style='color:#5E6670;font-size:0.7rem;text-transform:uppercase;"
                "letter-spacing:0.08em;margin:8px 0 4px'>CASE MANAGEMENT</p>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<p style='color:#5E6670;font-size:0.7rem;text-transform:uppercase;"
                "letter-spacing:0.08em;margin:0 0 4px'>MY CASES</p>",
                unsafe_allow_html=True,
            )

        st.page_link("pages/03_intake.py", label="➕ New Case")
        st.page_link("pages/06_voice.py",  label="🎙 Voice Intake")
        st.page_link("pages/04_track.py",  label="🔍 Track Case")

        st.markdown("---")
        st.markdown(
            f"<p style='font-size:0.72rem;color:#0A66C2'>"
            f"Signed in as <strong>{user.get('username', role)}</strong></p>",
            unsafe_allow_html=True,
        )
        if st.button("🚪 Log Out", use_container_width=True, key="cf_logout"):
            st.session_state.pop("cf_user", None)
            st.rerun()
