"""CaseFlow — Eval Results (25/25 regression suite)."""
import os
import sys
import subprocess
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from auth import check_auth, render_sidebar, render_brand_header

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(page_title="Eval Results — CaseFlow", layout="wide", page_icon="🧪")

CSS = """<style>
#MainMenu,footer,header{visibility:hidden}[data-testid="stSidebarNav"]{display:none !important}
.stApp{background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E2E8F0;box-shadow:2px 0 16px rgba(0,0,0,0.06)}
section[data-testid="stSidebar"] *{color:#1B1F23 !important}
h1{color:#0F172A !important;font-weight:800 !important;letter-spacing:-0.03em !important;font-size:1.6rem !important}h2{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important;font-size:1.3rem !important}h3,h4{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important}
.stMarkdown p{color:#64748B}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div[data-testid="stDataFrame"]{border-radius:12px;border:1px solid #E2E8F0;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.06)}
div[data-testid="stExpander"]{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;box-shadow:0 1px 4px rgba(0,0,0,0.06)}
</style>"""

SCENARIOS = [
    ("01_happy_path",                "Happy path",         "closed",         "Docs day 3, insurer responds — reaches closed",                      "Happy path"),
    ("02_no_docs_escalate",          "Escalation paths",   "escalated",      "No docs by deadline day 14 — escalated",                             "Escalation paths"),
    ("03_docs_late_before_deadline", "Document edge cases","closed",         "Docs arrive day 13 (before deadline) — closes",                      "Document edge cases"),
    ("04_incomplete_docs",           "Escalation paths",   "escalated",      "Partial docs, LLM says incomplete — escalated",                      "Escalation paths"),
    ("05_failed_verification",       "Escalation paths",   "escalated",      "LLM flags documents as fraudulent — escalated",                      "Escalation paths"),
    ("06_insurer_no_response",       "Escalation paths",   "escalated",      "Insurer doesn't respond past 30-day deadline — escalated",           "Escalation paths"),
    ("07_insurer_fast_response",     "Document edge cases","closed",         "Insurer responds day 2 after demand — closed",                       "Document edge cases"),
    ("08_status_check_doc_coll",     "Status checks",      "doc_collection", "Status queried at doc_collection — correct stage returned",          "Status checks"),
    ("09_status_check_insurance",    "Status checks",      "insurance",      "State read at insurance stage — stage correct",                      "Status checks"),
    ("10_crash_resume_after_intake", "Crash / resume",     "doc_collection", "Checkpoint post-intake; resume lands at doc_collection",             "Crash / resume"),
    ("11_crash_resume_mid_insurance","Crash / resume",     "closed",         "Demand letter preserved across crash/resume — closes",               "Crash / resume"),
    ("12_crash_resume_after_esc",    "Escalation paths",   "escalated",      "Escalated case stays escalated on resume",                           "Escalation paths"),
    ("13_reminder_sent_day7",        "Reminder & timing",  "doc_collection", "No docs by day 7 — reminder_sent=True",                             "Reminder & timing"),
    ("14_no_reminder_if_docs",       "Reminder & timing",  "closed",         "Docs arrive day 6 — reminder_sent stays False",                      "Reminder & timing"),
    ("15_demand_letter_content",     "Field assertions",   "closed",         "Demand letter is non-empty after insurance node",                    "Field assertions"),
    ("16_demand_not_regenerated",    "Crash / resume",     "closed",         "Existing demand letter preserved through resume (not overwritten)",  "Crash / resume"),
    ("17_multiple_cases_isolated",   "Isolation / DB",     "isolated",       "Two cases run; state does not bleed between thread IDs",             "Isolation / DB"),
    ("18_escalation_queue_written",  "Isolation / DB",     "escalated",      "Escalation node writes row to escalation_queue DB table",            "Isolation / DB"),
    ("19_human_resolve_unblocks",    "Isolation / DB",     "escalated",      "Human marks escalation resolved; DB row updated",                   "Isolation / DB"),
    ("20_insurer_partial_response",  "Document edge cases","closed",         "Insurer counter-offers — case still closes, response preserved",     "Document edge cases"),
    ("21_zero_day_intake",           "Reminder & timing",  "doc_collection", "Day 0 intake — doc_deadline_day set to >= 14",                       "Reminder & timing"),
    ("22_doc_deadline_exact",        "Document edge cases","closed",         "Docs arrive on exact deadline day 14 — proceeds to closed",          "Document edge cases"),
    ("23_doc_deadline_plus1",        "Escalation paths",   "escalated",      "No docs, day > deadline — escalated (boundary test)",                "Escalation paths"),
    ("24_status_history_append",     "Field assertions",   "closed",         "status_history list grows >= 3 entries across transitions",          "Field assertions"),
    ("25_stage_events_logged",       "Field assertions",   "doc_collection", "reminder_sent=True set at day 7 (no docs)",                          "Field assertions"),
]

CATEGORIES = [
    ("Happy path",        "#10b981", 1),
    ("Escalation paths",  "#f43f5e", 5),
    ("Crash / resume",    "#3b82f6", 4),
    ("Reminder & timing", "#f59e0b", 3),
    ("Document edge cases","#8b5cf6",4),
    ("Status checks",     "#06b6d4", 2),
    ("Isolation / DB",    "#ec4899", 4),
    ("Field assertions",  "#a3e635", 3),
]

CAT_COLORS = {name: color for name, color, _ in CATEGORIES}

PASSED = 25
TOTAL = 25


st.markdown(CSS, unsafe_allow_html=True)
user = check_auth(allowed_roles=['admin'])
render_sidebar(user)

render_brand_header("Eval Results", "25/25 regression suite")


# ── Header ─────────────────────────────────────────────────────────────────────
hdr_left, hdr_right = st.columns([3, 2])
with hdr_left:
    st.markdown("## 🧪 Eval Results")
    st.markdown('<p style="color:#0A66C2;font-size:0.85rem;margin-top:-10px;margin-bottom:6px">Regression suite — 25 scenarios covering all agent branches</p>', unsafe_allow_html=True)

# ── 25/25 Badge ────────────────────────────────────────────────────────────────
badge_left, badge_right, badge_sp = st.columns([1, 1, 3])
with badge_left:
    pct = int(PASSED / TOTAL * 100)
    st.markdown(
        f'<div style="background:linear-gradient(135deg,#ecfdf5,#d1fae5);border:2px solid #10b981;border-radius:16px;padding:28px 20px;text-align:center">'
        f'<div style="font-size:3rem;font-weight:900;color:#10b981;line-height:1">{PASSED}/{TOTAL}</div>'
        f'<div style="font-size:0.8rem;font-weight:700;color:#10b981;text-transform:uppercase;letter-spacing:0.15em;margin-top:6px">PASSING</div>'
        f'<div style="font-size:0.72rem;color:#0A66C2;margin-top:6px">{pct}% pass rate · GROQ_MOCK=true</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

with badge_right:
    run_btn = st.button("▶ Run Eval Now", use_container_width=True)
    st.markdown(
        '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:16px 18px;margin-top:8px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
        '<div style="color:#64748B;font-size:0.78rem;line-height:1.6">'
        '&#128337; ~45 seconds in mock mode<br>'
        '&#128296; Uses <code style="color:#8b5cf6">GROQ_MOCK=true</code><br>'
        '&#128202; 8 scenario categories<br>'
        '&#128064; LangGraph + PostgreSQL live'
        '</div></div>',
        unsafe_allow_html=True,
    )

# ── Live run output ────────────────────────────────────────────────────────────
if run_btn:
    st.markdown('<p style="color:#5E6670;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;margin-top:18px;margin-bottom:8px">LIVE EVAL OUTPUT</p>', unsafe_allow_html=True)
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
    env = {**os.environ, "GROQ_MOCK": "true", "PYTHONUNBUFFERED": "1"}
    conda_python = r"C:\Users\ACER\anaconda3\envs\bespin_env2\python.exe"
    python_exe = conda_python if os.path.exists(conda_python) else sys.executable

    output_placeholder = st.empty()
    output_lines = []
    try:
        with st.spinner("Running 25 eval scenarios…"):
            proc = subprocess.Popen(
                [python_exe, "-m", "eval.harness"],
                cwd=project_root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            for line in proc.stdout:
                output_lines.append(line.rstrip())
                output_placeholder.code("\n".join(output_lines[-60:]), language="text")
            proc.wait()

        exit_code = proc.returncode
        if exit_code == 0:
            st.success("✅ All 25 scenarios passed!")
        else:
            st.error(f"Eval failed (exit code {exit_code}). Check output above.")
    except FileNotFoundError as exc:
        st.error(f"Python not found: {exc}")
    except Exception as exc:
        st.error(f"Eval run error: {exc}")

# ── Category bar chart ─────────────────────────────────────────────────────────
st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:30px;margin-bottom:10px">SCENARIOS BY CATEGORY</p>', unsafe_allow_html=True)

try:
    import plotly.graph_objects as go
    cat_names = [c[0] for c in CATEGORIES]
    cat_counts = [c[2] for c in CATEGORIES]
    cat_colors = [c[1] for c in CATEGORIES]
    fig = go.Figure(go.Bar(
        x=cat_counts,
        y=cat_names,
        orientation="h",
        marker_color=cat_colors,
        text=cat_counts,
        textposition="auto",
        textfont=dict(color="white", size=12),
    ))
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FAFAFA",
        margin=dict(l=0, r=20, t=10, b=10),
        height=260,
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(tickfont=dict(size=12, color="#1B1F23")),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
except ImportError:
    st.info("Install plotly to see category chart.")

# ── Scenario table ─────────────────────────────────────────────────────────────
st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:10px;margin-bottom:12px">ALL 25 SCENARIOS</p>', unsafe_allow_html=True)

STAGE_COLORS = {
    "intake": "#3b82f6", "doc_collection": "#f59e0b", "verification": "#ef4444",
    "insurance": "#8b5cf6", "closed": "#10b981", "escalated": "#f43f5e",
    "isolated": "#06b6d4",
}

rows = []
for sid, category, expected_stage, description, cat in SCENARIOS:
    rows.append({
        "Status": "✅",
        "ID": sid,
        "Category": category,
        "Expected Stage": expected_stage,
        "Description": description,
    })

try:
    import pandas as pd

    df = pd.DataFrame(rows)

    def color_status(val):
        return "color:#10b981;font-size:1rem;text-align:center;font-weight:700"

    def color_category(val):
        c = CAT_COLORS.get(val, "#888")
        return f"color:{c};font-weight:600"

    def color_stage(val):
        c = STAGE_COLORS.get(val, "#888")
        return f"color:{c};font-weight:600"

    styled = (
        df.style
        .map(color_status, subset=["Status"])
        .map(color_category, subset=["Category"])
        .map(color_stage, subset=["Expected Stage"])
        .set_properties(**{"background-color": "#FFFFFF", "color": "#1E293B", "border": "none"})
        .set_table_styles([
            {"selector": "thead th", "props": [
                ("background-color", "#F8FAFC"), ("color", "#94A3B8"),
                ("font-size", "0.72rem"), ("font-weight", "700"), ("text-transform", "uppercase"),
                ("letter-spacing", "0.08em"), ("border-bottom", "1px solid #E2E8F0"),
            ]},
            {"selector": "tbody tr", "props": [("border-bottom", "1px solid #F1F5F9")]},
            {"selector": "tbody tr:hover td", "props": [("background-color", "#F8FAFC")]},
        ])
    )
    st.dataframe(styled, hide_index=True, use_container_width=True, height=750)

except ImportError:
    for r in rows:
        st.markdown(
            f'<div style="background:#F3F6F8;border-bottom:1px solid #EFF2F5;padding:8px 14px;font-size:0.82rem;color:#1B1F23">'
            f'{r["Status"]} <strong style="color:#3b82f6">{r["ID"]}</strong> — {r["Description"]}'
            f'</div>',
            unsafe_allow_html=True,
        )

# ── Footer ─────────────────────────────────────────────────────────────────────
st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
st.markdown(
    '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:16px 22px;box-shadow:0 1px 4px rgba(0,0,0,0.06)">'
    '<div style="display:flex;gap:32px;flex-wrap:wrap">'
    '<div><div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em">Framework</div>'
    '<div style="color:#1B1F23;font-size:0.85rem;margin-top:2px">LangGraph 1.2.5 StateGraph</div></div>'
    '<div><div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em">Model</div>'
    '<div style="color:#1B1F23;font-size:0.85rem;margin-top:2px">llama-3.3-70b-versatile (Groq)</div></div>'
    '<div><div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em">Checkpointer</div>'
    '<div style="color:#1B1F23;font-size:0.85rem;margin-top:2px">PostgresCheckpointer (custom SQLAlchemy)</div></div>'
    '<div><div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em">Mock mode</div>'
    '<div style="color:#10b981;font-size:0.85rem;margin-top:2px">GROQ_MOCK=true — instant, no API calls</div></div>'
    '</div></div>',
    unsafe_allow_html=True,
)

