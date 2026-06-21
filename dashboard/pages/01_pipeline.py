"""CaseFlow — Pipeline Analytics."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from auth import check_auth, render_sidebar, render_brand_header

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")

st.set_page_config(page_title="Pipeline — CaseFlow", layout="wide", page_icon="📊")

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
div.stPlotlyChart{border-radius:10px;overflow:hidden}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div[data-testid="stDataFrame"]{border-radius:12px;border:1px solid #E2E8F0;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.06)}
</style>"""

STAGE_COLORS = {
    "intake": "#3b82f6",
    "doc_collection": "#f59e0b",
    "verification": "#ef4444",
    "insurance": "#8b5cf6",
    "closed": "#10b981",
    "escalated": "#f43f5e",
}
PIPELINE_ORDER = ["intake", "doc_collection", "verification", "insurance", "closed"]


@st.cache_resource
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True)


st.markdown(CSS, unsafe_allow_html=True)
user = check_auth(allowed_roles=['admin'])
render_sidebar(user)

render_brand_header("Pipeline Analytics", "Real-time case pipeline monitoring")

if "last_refresh" not in st.session_state:
    st.session_state.last_refresh = time.time()
elapsed = int(time.time() - st.session_state.last_refresh)
if elapsed >= 30:
    st.session_state.last_refresh = time.time()
    st.rerun()


h_col, r_col = st.columns([6, 1])
with h_col:
    st.markdown("## 📊 Pipeline Analytics")
    st.markdown(f'<p style="color:#0A66C2;font-size:0.78rem;margin-top:-10px">Real-time case pipeline monitoring &nbsp;·&nbsp; Updated {elapsed}s ago</p>', unsafe_allow_html=True)
with r_col:
    st.markdown("<div style='padding-top:12px'>", unsafe_allow_html=True)
    if st.button("🔄 Refresh"):
        st.session_state.last_refresh = time.time()
        st.rerun()

try:
    engine = get_engine()
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM cases")).scalar() or 0
        active = conn.execute(text("SELECT COUNT(*) FROM cases WHERE current_stage NOT IN ('closed','escalated')")).scalar() or 0
        esc_count = conn.execute(text("SELECT COUNT(*) FROM cases WHERE current_stage='escalated'")).scalar() or 0
        esc_rate = round(esc_count / total * 100, 1) if total > 0 else 0
        stage_rows = conn.execute(text("SELECT current_stage, COUNT(*) as cnt FROM cases GROUP BY current_stage ORDER BY cnt DESC")).fetchall()
        avg_rows = conn.execute(text("SELECT current_stage, AVG(simulated_day) as avg_day FROM cases GROUP BY current_stage")).fetchall()
        recent = conn.execute(text("SELECT case_id, client_name, current_stage, simulated_day, updated_at FROM cases ORDER BY updated_at DESC LIMIT 20")).fetchall()

    # ── KPI row ────────────────────────────────────────────────────────────────
    k1, k2, k3 = st.columns(3)
    esc_color = "#f43f5e" if esc_rate > 20 else "#10b981"
    for col, val, label, color in [
        (k1, total,         "Total Cases",      "#3b82f6"),
        (k2, active,        "Active Cases",     "#f59e0b"),
        (k3, f"{esc_rate}%","Escalation Rate",  esc_color),
    ]:
        col.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:22px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 16px rgba(0,0,0,0.04)"><div style="font-size:2.2rem;font-weight:700;color:{color};line-height:1.1">{val}</div><div style="font-size:0.78rem;color:#5E6670;text-transform:uppercase;letter-spacing:0.05em;margin-top:4px">{label}</div></div>', unsafe_allow_html=True)

    st.markdown("")

    # ── Funnel + Bar ───────────────────────────────────────────────────────────
    col_funnel, col_bar = st.columns(2)
    stage_map = {r[0]: r[1] for r in stage_rows}

    with col_funnel:
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">PIPELINE FUNNEL</p>', unsafe_allow_html=True)
        funnel_stages = [s for s in PIPELINE_ORDER if s in stage_map]
        if funnel_stages:
            fig_f = go.Figure(go.Funnel(
                y=funnel_stages, x=[stage_map[s] for s in funnel_stages],
                textinfo="value+percent initial",
                marker=dict(color=[STAGE_COLORS[s] for s in funnel_stages]),
                connector=dict(line=dict(color="#E2E8F0", width=1)),
                textfont=dict(color="white", size=12),
            ))
            if "escalated" in stage_map:
                fig_f.add_annotation(text=f"⚠ {stage_map['escalated']} escalated", x=0.5, y=-0.1, xref="paper", yref="paper", showarrow=False, font=dict(color="#f43f5e", size=11))
            fig_f.update_layout(template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FAFAFA", margin=dict(l=10,r=10,t=10,b=20), height=320, font=dict(color="#1B1F23"))
            st.plotly_chart(fig_f, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("No pipeline data yet.")

    with col_bar:
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">CASES BY STAGE</p>', unsafe_allow_html=True)
        all_stages = [r[0] for r in stage_rows]
        if all_stages:
            fig_b = go.Figure(go.Bar(
                x=[r[1] for r in stage_rows], y=all_stages, orientation="h",
                marker_color=[STAGE_COLORS.get(s, "#888") for s in all_stages],
                text=[r[1] for r in stage_rows], textposition="auto",
                textfont=dict(color="white", size=12),
            ))
            fig_b.update_layout(template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FAFAFA", margin=dict(l=0,r=20,t=10,b=10), height=320, xaxis=dict(showgrid=False,zeroline=False,showticklabels=False), yaxis=dict(tickfont=dict(size=12,color="#1B1F23")), showlegend=False)
            st.plotly_chart(fig_b, use_container_width=True, config={"displayModeBar": False})

    # ── Avg day line ───────────────────────────────────────────────────────────
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">AVERAGE SIMULATED DAY AT STAGE</p>', unsafe_allow_html=True)
    avg_map = {r[0]: round(float(r[1]), 1) for r in avg_rows if r[1] is not None}
    avg_ordered = [(s, avg_map[s]) for s in PIPELINE_ORDER if s in avg_map]
    if avg_ordered:
        xs, ys = [a[0] for a in avg_ordered], [a[1] for a in avg_ordered]
        fig_l = go.Figure()
        fig_l.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines+markers+text",
            line=dict(color="#3b82f6", width=2),
            marker=dict(size=10, color=[STAGE_COLORS.get(s, "#3b82f6") for s in xs]),
            text=[f"Day {v}" for v in ys], textposition="top center",
            textfont=dict(color="#E7E9EA", size=11),
        ))
        fig_l.update_layout(template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FAFAFA", margin=dict(l=10,r=10,t=10,b=10), height=200, xaxis=dict(tickfont=dict(color="#1B1F23",size=11),gridcolor="#E2E8F0"), yaxis=dict(tickfont=dict(color="#5E6670",size=10),gridcolor="#E2E8F0",title="Avg Day"), showlegend=False)
        st.plotly_chart(fig_l, use_container_width=True, config={"displayModeBar": False})

    # ── Cases table — native st.dataframe with Pandas Styler ──────────────────
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">RECENT CASES</p>', unsafe_allow_html=True)
    if recent:
        rows = []
        for r in recent:
            ts = r.updated_at
            ts_str = ts.strftime("%b %d, %H:%M") if hasattr(ts, "strftime") else str(ts)[:16]
            rows.append({"Case ID": r.case_id, "Client": r.client_name or "—", "Stage": r.current_stage, "Day": f"Day {r.simulated_day}", "Updated": ts_str})
        df = pd.DataFrame(rows)

        def color_stage_cell(val):
            c = STAGE_COLORS.get(val, "#555")
            return f"background-color:{c};color:white;border-radius:4px;font-weight:600;text-align:center"

        styled = (
            df.style
            .map(color_stage_cell, subset=["Stage"])
            .set_properties(**{"background-color": "#FFFFFF", "color": "#1E293B", "border": "none"})
            .set_table_styles([
                {"selector": "thead th", "props": [("background-color", "#F8FAFC"), ("color", "#94A3B8"), ("font-size", "0.72rem"), ("font-weight", "700"), ("text-transform", "uppercase"), ("letter-spacing", "0.08em"), ("border-bottom", "1px solid #E2E8F0")]},
                {"selector": "tbody tr:hover td", "props": [("background-color", "#F8FAFC")]},
            ])
        )
        st.dataframe(styled, hide_index=True, use_container_width=True)
    else:
        st.info("No cases yet — submit one from the New Case page.")

except Exception as exc:
    st.error(f"Database error: {exc}")
    st.code("docker compose up -d postgres redis")

