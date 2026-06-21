"""CaseFlow — Login + Home Dashboard."""
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))  # for auth.py

import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")

st.set_page_config(page_title="CaseFlow", page_icon="⚖️", layout="wide", initial_sidebar_state="expanded")

from auth import USERS, CSS as AUTH_CSS, check_auth, render_sidebar, render_brand_header  # noqa: E402

CSS = """<style>
#MainMenu,footer,header{visibility:hidden}[data-testid="stSidebarNav"]{display:none !important}
.stApp{background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E2E8F0;box-shadow:2px 0 16px rgba(0,0,0,0.06)}
section[data-testid="stSidebar"] *{color:#1B1F23 !important}
div[data-testid="metric-container"]{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:20px 24px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 16px rgba(0,0,0,0.04)}
div[data-testid="metric-container"] label{color:#5E6670 !important;font-size:0.82rem !important}
div[data-testid="metric-container"] div[data-testid="metric-value"]{color:#1B1F23 !important}
h1{color:#0F172A !important;font-weight:800 !important;letter-spacing:-0.03em !important;font-size:1.6rem !important}h2{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important;font-size:1.3rem !important}h3,h4{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important}
p{color:#64748B}
.stMarkdown p{color:#64748B}
div[data-testid="stHorizontalBlock"]{gap:1rem}
div.stPlotlyChart{border-radius:10px;overflow:hidden}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div.stTextInput input{background:#FFFFFF !important;color:#0F172A !important;border:1.5px solid #CBD5E1 !important;border-radius:9px !important;box-shadow:0 1px 2px rgba(0,0,0,0.04) !important;font-size:0.875rem !important}
</style>"""

STAGE_COLORS = {
    "intake": "#3b82f6", "doc_collection": "#f59e0b", "verification": "#ef4444",
    "insurance": "#8b5cf6", "closed": "#10b981", "escalated": "#f43f5e",
}
STAGE_ORDER = ["intake", "doc_collection", "verification", "insurance", "closed", "escalated"]


@st.cache_resource
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True)


def db_ok() -> bool:
    try:
        with get_engine().connect() as c:
            c.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


# ── Login Gate ─────────────────────────────────────────────────────────────────
if "cf_user" not in st.session_state:
    st.markdown(AUTH_CSS, unsafe_allow_html=True)
    st.markdown(
        '<style>'
        'div.stForm{background:#F3F6F8;border:1px solid #E2E8F0;border-radius:14px;padding:8px 16px}'
        'div[data-testid="stForm"]{background:#F3F6F8;border:1px solid #E2E8F0;border-radius:14px}'
        '</style>',
        unsafe_allow_html=True,
    )
    _, login_col, _ = st.columns([1, 2, 1])
    with login_col:
        st.markdown(
            '<div style="text-align:center;padding:40px 0 20px">'
            '<div style="font-size:2.2rem">⚖️</div>'
            '<h1 style="font-size:1.8rem;margin:8px 0 4px">CaseFlow</h1>'
            '<p style="color:#0A66C2;font-size:0.9rem;margin-bottom:28px">Legal Intake Agent — sign in to continue</p>'
            '</div>',
            unsafe_allow_html=True,
        )
        with st.form("login_form"):
            username = st.text_input("Username", placeholder="admin or client")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Sign In", use_container_width=True)

        if submitted:
            u = USERS.get((username or "").strip().lower())
            if u and u["password"] == (password or "").strip():
                st.session_state.cf_user = {**u, "username": username.strip()}
                st.rerun()
            else:
                st.error("Invalid username or password.")

        st.markdown(
            '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;'
            'padding:10px 16px;margin-top:16px">'
            '<p style="color:#5E6670;font-size:0.76rem;margin:0 0 4px">Demo credentials</p>'
            '<div style="font-size:0.82rem;color:#1B1F23;line-height:1.9">'
            '<code style="color:#0A66C2">admin</code> / <code>admin123</code> &nbsp;— Staff: all pages<br>'
            '<code style="color:#10b981">client</code> / <code>client123</code> &nbsp;— Client: case pages only'
            '</div></div>',
            unsafe_allow_html=True,
        )
    st.stop()

# ── Logged in ──────────────────────────────────────────────────────────────────
user = st.session_state.cf_user

# Clients don't see the overview — redirect to Track Case
if user["role"] == "client":
    st.switch_page("pages/04_track.py")

# Admin: render full overview
st.markdown(CSS, unsafe_allow_html=True)

if "last_refresh" not in st.session_state:
    st.session_state.last_refresh = time.time()
elapsed = int(time.time() - st.session_state.last_refresh)
if elapsed >= 30:
    st.session_state.last_refresh = time.time()
    st.rerun()

render_sidebar(user)
render_brand_header("Overview", "Staff monitoring dashboard")

# ── Header ─────────────────────────────────────────────────────────────────────
online = db_ok()
status_style = "color:#10b981;background:rgba(16,185,129,0.1);border:1px solid #10b981" if online else "color:#f43f5e;background:rgba(244,63,94,0.1);border:1px solid #f43f5e"
status_text = "● Agent Running" if online else "● DB Offline"

h_col, s_col, r_col = st.columns([5, 1, 1])
with h_col:
    st.markdown("## ⚖️ CaseFlow — Legal Intake Monitor")
with s_col:
    st.markdown(f'<div style="padding-top:14px"><span style="{status_style};padding:4px 12px;border-radius:9999px;font-size:0.82rem;font-weight:600">{status_text}</span></div>', unsafe_allow_html=True)
with r_col:
    st.markdown("<div style='padding-top:8px'>", unsafe_allow_html=True)
    if st.button("🔄 Refresh"):
        st.session_state.last_refresh = time.time()
        st.rerun()

st.markdown(f'<p style="color:#0A66C2;font-size:0.78rem;margin-top:-8px">Auto-refreshes every 30s &nbsp;·&nbsp; Last updated {elapsed}s ago</p>', unsafe_allow_html=True)

if not online:
    st.error("Cannot connect to Postgres. Run: `docker compose up -d postgres`")
    st.stop()

# ── Data ───────────────────────────────────────────────────────────────────────
engine = get_engine()
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM cases")).scalar() or 0
    closed = conn.execute(text("SELECT COUNT(*) FROM cases WHERE current_stage='closed'")).scalar() or 0
    open_esc = conn.execute(text("SELECT COUNT(*) FROM escalation_queue WHERE resolved=false")).scalar() or 0
    avg_days_raw = conn.execute(text("SELECT COALESCE(AVG(simulated_day),0) FROM cases WHERE current_stage='closed'")).scalar()
    avg_days = round(float(avg_days_raw), 1) if avg_days_raw else 0
    stage_rows = conn.execute(text("SELECT current_stage, COUNT(*) as cnt FROM cases GROUP BY current_stage")).fetchall()
    activity_rows = conn.execute(text(
        "SELECT se.case_id, se.stage, c.client_name, se.entered_day, se.created_at "
        "FROM stage_events se LEFT JOIN cases c ON se.case_id=c.case_id "
        "ORDER BY se.created_at DESC LIMIT 6"
    )).fetchall()

# ── KPI cards ─────────────────────────────────────────────────────────────────
st.markdown('<p style="color:#5E6670;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;margin-top:16px;margin-bottom:8px">KEY METRICS</p>', unsafe_allow_html=True)
k1, k2, k3, k4 = st.columns(4)
esc_color = "#f43f5e" if open_esc > 0 else "#10b981"
for col, icon, val, label, color in [
    (k1, "📁", total,         "Total Cases",       "#3b82f6"),
    (k2, "✅", closed,        "Cases Closed",      "#10b981"),
    (k3, "🚨", open_esc,      "Open Escalations",  esc_color),
    (k4, "⏱️", f"{avg_days}d","Avg Days to Close", "#8b5cf6"),
]:
    col.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:22px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 16px rgba(0,0,0,0.04)"><div style="font-size:1.5rem">{icon}</div><div style="font-size:2.2rem;font-weight:700;color:{color};line-height:1.1">{val}</div><div style="font-size:0.78rem;color:#5E6670;text-transform:uppercase;letter-spacing:0.05em;margin-top:4px">{label}</div></div>', unsafe_allow_html=True)

# ── Charts + Activity ──────────────────────────────────────────────────────────
st.markdown("")
left, right = st.columns([3, 2])

with left:
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">STAGE DISTRIBUTION</p>', unsafe_allow_html=True)
    stage_map = {r[0]: r[1] for r in stage_rows}
    ordered = [s for s in STAGE_ORDER if s in stage_map]
    if ordered:
        fig = go.Figure(go.Bar(
            x=[stage_map[s] for s in ordered], y=ordered, orientation="h",
            marker_color=[STAGE_COLORS.get(s, "#888") for s in ordered],
            text=[stage_map[s] for s in ordered], textposition="auto",
            textfont=dict(color="white", size=13),
        ))
        fig.update_layout(
            template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FAFAFA",
            margin=dict(l=0, r=20, t=10, b=10), height=280,
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(tickfont=dict(size=12, color="#1B1F23")), showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("No cases yet.")

with right:
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">RECENT ACTIVITY</p>', unsafe_allow_html=True)
    if activity_rows:
        items = []
        for row in activity_rows:
            dc = STAGE_COLORS.get(row.stage, "#888")
            client = row.client_name or row.case_id
            ts = row.created_at
            ts_str = ts.strftime("%b %d, %H:%M") if hasattr(ts, "strftime") else str(ts)[:16]
            items.append(
                f'<div style="display:flex;align-items:flex-start;gap:10px;padding:9px 0;border-bottom:1px solid #EFF2F5">'
                f'<div style="width:9px;height:9px;border-radius:50%;background:{dc};flex-shrink:0;margin-top:5px"></div>'
                f'<div><div style="font-weight:600;color:#1B1F23;font-size:0.87rem">{client} &rarr; <em style="color:{dc}">{row.stage}</em></div>'
                f'<div style="color:#5E6670;font-size:0.76rem;margin-top:2px">{row.case_id} &middot; Day {row.entered_day} &middot; {ts_str}</div>'
                f'</div></div>'
            )
        st.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:16px 20px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">{"".join(items)}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:24px;color:#0A66C2;text-align:center">No activity yet — submit a case to get started</div>', unsafe_allow_html=True)

# ── Footer ─────────────────────────────────────────────────────────────────────
st.markdown('<div style="margin-top:40px;padding:14px 0;border-top:1px solid #E2E8F0;color:#94A3B8;font-size:0.74rem;text-align:center;letter-spacing:0.01em">CaseFlow v1.0 &nbsp;·&nbsp; LangGraph + custom Postgres checkpointer &nbsp;·&nbsp; Eval: 25/25 passing &nbsp;·&nbsp; Groq llama-3.3-70b-versatile</div>', unsafe_allow_html=True)
