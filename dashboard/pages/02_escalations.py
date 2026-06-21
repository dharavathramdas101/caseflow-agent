"""CaseFlow — HITL Escalation Queue."""
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from auth import check_auth, render_sidebar, render_brand_header

import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")

st.set_page_config(page_title="Escalations — CaseFlow", layout="wide", page_icon="⚠️")

CSS = """<style>
#MainMenu,footer,header{visibility:hidden}[data-testid="stSidebarNav"]{display:none !important}
.stApp{background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E2E8F0;box-shadow:2px 0 16px rgba(0,0,0,0.06)}
section[data-testid="stSidebar"] *{color:#1B1F23 !important}
div[data-testid="metric-container"]{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:20px 24px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 16px rgba(0,0,0,0.04)}
div[data-testid="metric-container"] label{color:#5E6670 !important;font-size:0.82rem !important}
div[data-testid="metric-container"] div[data-testid="metric-value"]{color:#1B1F23 !important}
h1{color:#0F172A !important;font-weight:800 !important;letter-spacing:-0.03em !important;font-size:1.6rem !important}h2{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important;font-size:1.3rem !important}h3,h4{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important}
.stMarkdown p{color:#64748B}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div.stTextArea textarea{background:#F3F6F8 !important;color:#1B1F23 !important;border:1px solid #E2E8F0 !important;border-radius:8px !important;font-size:0.85rem !important}
div[data-testid="stDataFrame"]{border-radius:12px;border:1px solid #E2E8F0;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.06)}
</style>"""

STAGE_COLORS = {
    "intake": "#3b82f6", "doc_collection": "#f59e0b", "verification": "#ef4444",
    "insurance": "#8b5cf6", "closed": "#10b981", "escalated": "#f43f5e",
}


def urgency(days: int):
    if days > 3:
        return "#f43f5e", "rgba(244,63,94,0.07)", "color:#f43f5e;background:rgba(244,63,94,0.15)"
    elif days >= 1:
        return "#f59e0b", "rgba(245,158,11,0.07)", "color:#f59e0b;background:rgba(245,158,11,0.15)"
    return "#10b981", "rgba(16,185,129,0.07)", "color:#10b981;background:rgba(16,185,129,0.15)"


@st.cache_resource
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True)


st.markdown(CSS, unsafe_allow_html=True)
user = check_auth(allowed_roles=['admin'])
render_sidebar(user)

render_brand_header("Escalations", "Cases flagged for attorney review")

if "last_refresh" not in st.session_state:
    st.session_state.last_refresh = time.time()
elapsed = int(time.time() - st.session_state.last_refresh)
if elapsed >= 30:
    st.session_state.last_refresh = time.time()
    st.rerun()


h_col, r_col = st.columns([6, 1])
with h_col:
    st.markdown("## ⚠️ Escalation Queue")
    st.markdown(f'<p style="color:#0A66C2;font-size:0.78rem;margin-top:-10px">Cases requiring human review &nbsp;·&nbsp; Updated {elapsed}s ago</p>', unsafe_allow_html=True)
with r_col:
    st.markdown("<div style='padding-top:12px'>", unsafe_allow_html=True)
    if st.button("🔄 Refresh"):
        st.session_state.last_refresh = time.time()
        st.rerun()

try:
    engine = get_engine()
    now_utc = datetime.now(timezone.utc)

    with engine.connect() as conn:
        open_rows = conn.execute(text(
            "SELECT eq.id, eq.case_id, eq.reason, eq.stage_at_esc, eq.simulated_day, eq.created_at, c.client_name "
            "FROM escalation_queue eq LEFT JOIN cases c ON eq.case_id=c.case_id "
            "WHERE eq.resolved=false ORDER BY eq.created_at ASC"
        )).fetchall()
        resolved_rows = conn.execute(text(
            "SELECT eq.case_id, eq.reason, eq.stage_at_esc, eq.simulated_day, eq.resolved_at, eq.resolution "
            "FROM escalation_queue eq WHERE eq.resolved=true ORDER BY eq.resolved_at DESC LIMIT 50"
        )).fetchall()

    open_count = len(open_rows)
    if open_rows:
        dl = []
        for r in open_rows:
            c = r.created_at
            if c and hasattr(c, "tzinfo"):
                if c.tzinfo is None:
                    c = c.replace(tzinfo=timezone.utc)
                dl.append((now_utc - c).days)
            else:
                dl.append(0)
        avg_wait = round(sum(dl) / len(dl), 1)
    else:
        avg_wait = 0.0

    # ── KPIs ───────────────────────────────────────────────────────────────────
    k1, k2, _sp = st.columns([1, 1, 2])
    esc_c = "#f43f5e" if open_count > 0 else "#10b981"
    wc = "#f43f5e" if avg_wait > 3 else ("#f59e0b" if avg_wait >= 1 else "#10b981")
    k1.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:22px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 16px rgba(0,0,0,0.04)"><div style="font-size:2.2rem;font-weight:700;color:{esc_c}">{open_count}</div><div style="font-size:0.78rem;color:#5E6670;text-transform:uppercase;letter-spacing:0.05em;margin-top:4px">Open Escalations</div></div>', unsafe_allow_html=True)
    k2.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:22px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 16px rgba(0,0,0,0.04)"><div style="font-size:2.2rem;font-weight:700;color:{wc}">{avg_wait}d</div><div style="font-size:0.78rem;color:#5E6670;text-transform:uppercase;letter-spacing:0.05em;margin-top:4px">Avg Days Waiting</div></div>', unsafe_allow_html=True)

    # ── Open queue ─────────────────────────────────────────────────────────────
    st.markdown('<p style="color:#5E6670;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;margin-top:20px;margin-bottom:12px">OPEN ESCALATIONS</p>', unsafe_allow_html=True)

    if not open_rows:
        st.markdown('<div style="background:#0d2a1a;border:1px solid #10b981;border-radius:12px;padding:32px;text-align:center"><div style="font-size:2rem">&#10003;</div><div style="color:#10b981;font-weight:600;margin-top:8px">All clear — no open escalations</div><div style="color:#0A66C2;font-size:0.82rem;margin-top:4px">The agent is running without human intervention needed</div></div>', unsafe_allow_html=True)
    else:
        for row in open_rows:
            c = row.created_at
            if c and hasattr(c, "tzinfo"):
                if c.tzinfo is None:
                    c = c.replace(tzinfo=timezone.utc)
                days_w = (now_utc - c).days
                hours_w = int((now_utc - c).total_seconds() / 3600)
            else:
                days_w, hours_w = 0, 0
            border_c, bg_c, label_s = urgency(days_w)
            wait_lbl = f"{days_w}d" if days_w > 0 else f"{hours_w}h"
            client = row.client_name or row.case_id
            sc = STAGE_COLORS.get(row.stage_at_esc or "", "#555")
            badge = f'<span style="background:{sc};color:white;padding:2px 10px;border-radius:9999px;font-size:0.75rem;font-weight:600">{row.stage_at_esc or "unknown"}</span>'

            st.markdown(
                f'<div style="background:{bg_c};border:1px solid {border_c}44;border-left:4px solid {border_c};border-radius:12px;padding:18px 22px;margin-bottom:4px">'
                f'<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px">'
                f'<div><div style="font-size:1rem;font-weight:700;color:#1B1F23">&#128680; {row.case_id} &mdash; {client}</div>'
                f'<div style="font-size:0.82rem;color:#5E6670;margin-top:4px">Stage: {badge} &nbsp;&middot;&nbsp; Simulated Day {row.simulated_day}</div></div>'
                f'<span style="{label_s};padding:4px 12px;border-radius:9999px;font-size:0.82rem;font-weight:600">&#8987; Waiting {wait_lbl}</span>'
                f'</div>'
                f'<div style="background:#F3F6F8;border-radius:8px;padding:10px 14px">'
                f'<div style="color:#5E6670;font-size:0.7rem;text-transform:uppercase;letter-spacing:0.05em;margin-bottom:4px">Escalation Reason</div>'
                f'<div style="color:#1B1F23;font-size:0.85rem;line-height:1.5">{row.reason or "No reason provided"}</div>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            res_col, btn_col = st.columns([4, 1])
            with res_col:
                resolution = st.text_area(
                    "resolution", key=f"res_{row.id}",
                    placeholder="Describe the action taken or decision made...",
                    label_visibility="collapsed", height=80,
                )
            with btn_col:
                st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
                if st.button("✓ Mark Resolved", key=f"btn_{row.id}", use_container_width=True):
                    if not (resolution or "").strip():
                        st.warning("Please add resolution notes before marking as resolved.")
                    else:
                        with engine.connect() as conn:
                            conn.execute(text("UPDATE escalation_queue SET resolved=true, resolved_at=:now, resolution=:res WHERE id=:id"), {"now": now_utc, "res": resolution.strip(), "id": row.id})
                            conn.commit()
                        st.success(f"✅ {row.case_id} resolved!")
                        st.rerun()
            st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

    # ── Resolved history ───────────────────────────────────────────────────────
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:26px;margin-bottom:10px">RESOLVED HISTORY</p>', unsafe_allow_html=True)
    if resolved_rows:
        import pandas as pd
        rdata = []
        for r in resolved_rows:
            ts = r.resolved_at
            ts_str = ts.strftime("%b %d, %H:%M") if hasattr(ts, "strftime") else str(ts)[:16]
            rdata.append({
                "Case": r.case_id,
                "Reason": (r.reason or "")[:70] + ("…" if len(r.reason or "") > 70 else ""),
                "Stage": r.stage_at_esc or "—",
                "Day": r.simulated_day,
                "Resolved": ts_str,
                "Resolution": (r.resolution or "")[:70] + ("…" if len(r.resolution or "") > 70 else ""),
            })
        df = pd.DataFrame(rdata)

        def color_stage_cell(val):
            c = STAGE_COLORS.get(val, "#555")
            return f"background-color:{c};color:white;border-radius:4px;font-weight:600;text-align:center"

        styled = (
            df.style
            .map(color_stage_cell, subset=["Stage"])
            .set_properties(**{"background-color": "#FFFFFF", "color": "#1E293B", "border": "none"})
            .set_table_styles([{"selector": "thead th", "props": [("background-color", "#F8FAFC"), ("color", "#94A3B8"), ("font-size", "0.72rem"), ("font-weight", "700"), ("text-transform", "uppercase"), ("letter-spacing", "0.08em"), ("border-bottom", "1px solid #E2E8F0")]}])
        )
        st.dataframe(styled, hide_index=True, use_container_width=True)
    else:
        st.markdown('<div style="background:#F3F6F8;border:1px solid #E2E8F0;border-radius:10px;padding:18px;color:#0A66C2;text-align:center;font-size:0.85rem">No resolved escalations yet</div>', unsafe_allow_html=True)

except Exception as exc:
    st.error(f"Database error: {exc}")
    st.code("docker compose up -d postgres redis")

