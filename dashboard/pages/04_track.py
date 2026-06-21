"""CaseFlow — Track My Case."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from auth import check_auth, render_sidebar, render_brand_header

import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")

st.set_page_config(page_title="Track Case — CaseFlow", layout="wide", page_icon="🔍")

CSS = """<style>
#MainMenu,footer,header{visibility:hidden}[data-testid="stSidebarNav"]{display:none !important}
.stApp{background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E2E8F0;box-shadow:2px 0 16px rgba(0,0,0,0.06)}
section[data-testid="stSidebar"] *{color:#1B1F23 !important}
h1{color:#0F172A !important;font-weight:800 !important;letter-spacing:-0.03em !important;font-size:1.6rem !important}h2{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important;font-size:1.3rem !important}h3,h4{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important}
.stMarkdown p{color:#64748B}
div.stTextInput input{background:#F3F6F8 !important;color:#1B1F23 !important;border:1px solid #E2E8F0 !important;border-radius:8px !important;font-size:0.88rem !important}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div[data-testid="stExpander"]{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;box-shadow:0 1px 4px rgba(0,0,0,0.06)}
div[data-testid="stExpander"] summary{color:#1B1F23 !important;font-size:0.88rem}
</style>"""

STAGE_COLORS = {
    "intake": "#3b82f6", "doc_collection": "#f59e0b", "verification": "#ef4444",
    "insurance": "#8b5cf6", "closed": "#10b981", "escalated": "#f43f5e",
}

PIPELINE_ORDER = ["intake", "doc_collection", "verification", "insurance", "closed"]

NEXT_STEPS = {
    "intake":         ("🔄", "#3b82f6", "Case intake is being processed by the AI agent."),
    "doc_collection": ("📄", "#f59e0b", "Waiting for documents. Submit medical records, police report, and other evidence via <strong>➕ New Case → Continue a Case</strong>."),
    "verification":   ("🔍", "#ef4444", "Documents received and are currently being reviewed by our verification agent. No action needed."),
    "insurance":      ("📨", "#8b5cf6", "Demand letter has been sent to the insurer. Awaiting their response (up to 30 days)."),
    "escalated":      ("⚠️", "#f43f5e", "Case flagged for attorney review. Our team will contact you shortly."),
    "closed":         ("✅", "#10b981", "Case closed successfully. Settlement confirmed and case archived."),
}

REQUIRED_DOCS = [
    ("Medical Records", ["medical_record", "medical record", "clinic_report", "discharge_summary", "doctor_note", "health_record"]),
    ("Police / Incident Report", ["police", "incident_report", "accident_report", "incident report", "police_report"]),
    ("Proof of Lost Wages", ["wage", "salary", "pay_stub", "pay stub", "employer", "lost_income", "lost income"]),
    ("Hospital Invoice", ["hospital_invoice", "hospital invoice", "invoice", "billing", "bill", "itemized"]),
]

FILE_ICONS = {"pdf": "📄", "png": "🖼️", "jpg": "🖼️", "jpeg": "🖼️", "docx": "📝", "doc": "📝"}

VERIF_COLORS = {"passed": "#10b981", "incomplete": "#f59e0b", "failed": "#f43f5e"}


@st.cache_resource
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True)


def get_agent_state(case_id: str) -> dict:
    try:
        from caseflow.checkpointer import PostgresCheckpointer
        cp = PostgresCheckpointer(DATABASE_URL)
        tup = cp.get_tuple({"configurable": {"thread_id": case_id}})
        if tup and isinstance(tup.checkpoint, dict):
            return tup.checkpoint.get("channel_values", {})
    except Exception:
        pass
    return {}


def fuzzy_match_doc(doc_name: str, keywords: list[str]) -> bool:
    low = doc_name.lower()
    return any(kw in low for kw in keywords)


def file_chip(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    icon = FILE_ICONS.get(ext, "📎")
    return (
        f'<span style="display:inline-flex;align-items:center;gap:5px;background:#FFFFFF;'
        f'border:1px solid #E2E8F0;border-radius:6px;padding:4px 10px;'
        f'font-size:0.78rem;color:#1B1F23;margin:2px">{icon} {name}</span>'
    )


st.markdown(CSS, unsafe_allow_html=True)
user = check_auth(allowed_roles=['admin', 'client'])
render_sidebar(user)

render_brand_header("Track Case", "View case status and agent activity")


st.markdown("## 🔍 Track My Case")
st.markdown('<p style="color:#0A66C2;font-size:0.85rem;margin-top:-10px;margin-bottom:24px">Enter your Case ID to see status, documents, and agent reasoning</p>', unsafe_allow_html=True)

search_col, btn_col = st.columns([4, 1])
with search_col:
    query_id = st.text_input(
        "case_id_query", label_visibility="collapsed",
        placeholder="Enter Case ID — e.g. CF-20260621-1BA527",
        value=st.query_params.get("case_id", ""),
    )
with btn_col:
    st.markdown("<div style='padding-top:4px'>", unsafe_allow_html=True)
    search_btn = st.button("🔍 Find Case", use_container_width=True)

if search_btn or query_id:
    cid = (query_id or "").strip().upper()
    if not cid:
        st.warning("Please enter a Case ID.")
        st.stop()

    try:
        engine = get_engine()
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT case_id, client_name, phone, email, incident_date, current_stage, simulated_day, created_at, updated_at FROM cases WHERE UPPER(case_id)=:cid"),
                {"cid": cid},
            ).fetchone()
            if row:
                events = conn.execute(
                    text("SELECT stage, entered_day, exited_day FROM stage_events WHERE case_id=:cid ORDER BY entered_day ASC"),
                    {"cid": row.case_id},
                ).fetchall()
            else:
                events = []
    except Exception as exc:
        st.error(f"Database error: {exc}")
        st.stop()

    if not row:
        st.markdown(
            f'<div style="background:#fff5f5;border:1px solid #f43f5e44;border-left:4px solid #f43f5e;border-radius:12px;padding:24px">'
            f'<div style="color:#f43f5e;font-size:1rem;font-weight:600">&#10060; Case not found</div>'
            f'<div style="color:#5E6670;font-size:0.85rem;margin-top:6px">No case with ID <strong style="color:#1B1F23;font-family:monospace">{cid}</strong> found.<br>'
            f'Check your confirmation, or go to <strong style="color:#1B1F23">➕ New Case</strong> to submit.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.stop()

    stage = row.current_stage or "unknown"
    color = STAGE_COLORS.get(stage, "#888")
    client = row.client_name or "—"
    badge = f'<span style="background:{color};color:white;padding:4px 14px;border-radius:9999px;font-size:0.85rem;font-weight:700">{stage}</span>'

    # Fetch agent state from checkpointer
    agent_state = get_agent_state(row.case_id)

    # ── Header card ────────────────────────────────────────────────────────────
    contact_parts = []
    if row.phone:
        contact_parts.append(f'📞 {row.phone}')
    if row.email:
        contact_parts.append(f'✉ {row.email}')
    if row.incident_date:
        contact_parts.append(f'📅 Incident: {row.incident_date}')
    contact_html = (
        f'<div style="color:#5E6670;font-size:0.78rem;margin-top:6px">{" &nbsp;&nbsp;·&nbsp;&nbsp; ".join(contact_parts)}</div>'
        if contact_parts else ""
    )
    updated = row.updated_at
    updated_str = updated.strftime("%b %d, %Y at %H:%M UTC") if hasattr(updated, "strftime") else str(updated)[:16]

    st.markdown(
        f'<div style="background:#F3F6F8;border:1px solid {color}55;border-left:4px solid {color};border-radius:14px;padding:24px 28px;margin-bottom:20px">'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px">'
        f'<div><div style="font-size:1.25rem;font-weight:700;color:#1B1F23">{client}</div>'
        f'<div style="font-family:monospace;color:#3b82f6;font-size:0.85rem;margin-top:4px">{row.case_id}</div>'
        f'{contact_html}</div>'
        f'<div style="text-align:right">{badge}<div style="color:#5E6670;font-size:0.72rem;margin-top:8px">Day {row.simulated_day} &nbsp;·&nbsp; Updated {updated_str}</div></div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    # ── Stage timeline ─────────────────────────────────────────────────────────
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:12px">CASE JOURNEY</p>', unsafe_allow_html=True)

    completed = set(e.stage for e in events if e.exited_day is not None)
    event_stages = set(e.stage for e in events)

    # Fallback: if stage_events DB table is empty (mock mode), infer from current stage position
    _FULL_ORDER = ["intake", "doc_collection", "verification", "insurance", "closed", "escalated"]
    if not event_stages and stage in _FULL_ORDER:
        if stage == "escalated":
            event_stages = {"intake", "doc_collection", "verification", "insurance", "escalated"}
        else:
            idx = _FULL_ORDER.index(stage)
            event_stages = set(_FULL_ORDER[:idx]) | {stage}

    timeline_parts = []
    for i, s in enumerate(PIPELINE_ORDER):
        sc = STAGE_COLORS.get(s, "#555")
        is_current = s == stage
        is_done = s in completed or (s in event_stages and s != stage and not is_current)

        if is_current:
            bg = sc; text_c = "white"; border = f"border:2px solid {sc}"; dot = "●"
        elif is_done:
            bg = f"{sc}22"; text_c = sc; border = f"border:1px solid {sc}66"; dot = "✓"
        else:
            bg = "#F8FAFC"; text_c = "#94A3B8"; border = "border:1px solid #E2E8F0"; dot = "○"

        label = s.replace("_", " ").title()
        timeline_parts.append(
            f'<div style="flex:1;text-align:center">'
            f'<div style="background:{bg};{border};border-radius:10px;padding:10px 6px">'
            f'<div style="font-size:1rem;color:{text_c}">{dot}</div>'
            f'<div style="font-size:0.72rem;font-weight:600;color:{text_c};margin-top:4px;white-space:nowrap">{label}</div>'
            f'</div></div>'
        )
        if i < len(PIPELINE_ORDER) - 1:
            conn_c = sc if is_done else "#E2E8F0"
            timeline_parts.append(f'<div style="flex:0 0 12px;display:flex;align-items:center;justify-content:center;color:{conn_c};font-size:0.9rem;margin-top:-8px">→</div>')

    if stage == "escalated":
        esc_sc = STAGE_COLORS["escalated"]
        timeline_parts.append(
            f'<div style="flex:0 0 12px;display:flex;align-items:center;justify-content:center;color:{esc_sc};font-size:0.9rem;margin-top:-8px">⚠</div>'
            f'<div style="flex:0 0 auto;text-align:center">'
            f'<div style="background:{esc_sc};border:2px solid {esc_sc};border-radius:10px;padding:10px 12px">'
            f'<div style="font-size:1rem;color:white">!</div>'
            f'<div style="font-size:0.72rem;font-weight:600;color:white;margin-top:4px">Escalated</div>'
            f'</div></div>'
        )

    st.markdown(
        f'<div style="display:flex;gap:4px;align-items:stretch;background:#F3F6F8;border:1px solid #E2E8F0;border-radius:12px;padding:16px">{"".join(timeline_parts)}</div>',
        unsafe_allow_html=True,
    )

    # ── What's needed next ─────────────────────────────────────────────────────
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:22px;margin-bottom:10px">WHAT HAPPENS NEXT</p>', unsafe_allow_html=True)
    icon, nc, msg = NEXT_STEPS.get(stage, ("ℹ️", "#94A3B8", "Status unknown."))
    st.markdown(
        f'<div style="background:#F3F6F8;border:1px solid {nc}44;border-left:4px solid {nc};border-radius:12px;padding:18px 22px">'
        f'<div style="font-size:1.4rem;margin-bottom:8px">{icon}</div>'
        f'<div style="color:#1B1F23;font-size:0.92rem;line-height:1.6">{msg}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Documents Panel ────────────────────────────────────────────────────────
    docs_received = agent_state.get("documents_received", []) or []
    st.markdown('<p style="color:#5E6670;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;margin-top:24px;margin-bottom:10px">DOCUMENTS</p>', unsafe_allow_html=True)

    doc_left, doc_right = st.columns([3, 2])

    with doc_left:
        if docs_received:
            chips = "".join(file_chip(d) for d in docs_received)
            st.markdown(
                f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:18px 22px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
                f'<div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:12px">'
                f'{len(docs_received)} DOCUMENT(S) RECEIVED</div>'
                f'<div style="display:flex;flex-wrap:wrap;gap:4px">{chips}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            status_msg = "Waiting for client documents." if stage == "doc_collection" else "No documents on file."
            st.markdown(
                f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:18px 22px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
                f'<div style="color:#0A66C2;font-size:0.85rem">{status_msg} '
                f'Use <strong style="color:#1B1F23">➕ New Case → Continue a Case</strong> to upload documents.</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    with doc_right:
        checklist_parts = []
        for req_name, keywords in REQUIRED_DOCS:
            matched = any(fuzzy_match_doc(d, keywords) for d in docs_received)
            if matched:
                icon_s = "✅"; color_s = "#10b981"
            elif stage in ("intake", "doc_collection"):
                icon_s = "⏳"; color_s = "#f59e0b"
            else:
                icon_s = "❌"; color_s = "#f43f5e"
            checklist_parts.append(
                f'<div style="display:flex;gap:8px;align-items:center;padding:5px 0;border-bottom:1px solid #EFF2F5">'
                f'<span style="color:{color_s}">{icon_s}</span>'
                f'<span style="color:#1B1F23;font-size:0.82rem">{req_name}</span>'
                f'</div>'
            )
        st.markdown(
            f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:14px 20px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
            f'<div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:10px">REQUIRED CHECKLIST</div>'
            f'{"".join(checklist_parts)}</div>',
            unsafe_allow_html=True,
        )

    # ── Verification Panel ─────────────────────────────────────────────────────
    verif_result = agent_state.get("verification_result", "") or ""
    verif_notes = agent_state.get("verification_notes", "") or ""

    # Doc detection count (for informational note only — do NOT override agent result)
    docs_matched = sum(1 for _, kws in REQUIRED_DOCS if any(fuzzy_match_doc(d, kws) for d in docs_received))
    missing_docs = [name for name, kws in REQUIRED_DOCS if not any(fuzzy_match_doc(d, kws) for d in docs_received)]

    if verif_result or stage in ("verification", "insurance", "closed", "escalated"):
        st.markdown('<p style="color:#5E6670;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;margin-top:24px;margin-bottom:10px">VERIFICATION RESULT</p>', unsafe_allow_html=True)
        vc = VERIF_COLORS.get(verif_result, "#94A3B8")
        badge_html = (
            f'<span style="background:{vc};color:white;padding:3px 14px;border-radius:9999px;font-size:0.85rem;font-weight:700">{verif_result or "pending"}</span>'
        )
        notes_block = (
            f'<div style="margin-top:12px;background:#F3F6F8;border-radius:8px;padding:10px 14px;color:#1B1F23;font-size:0.83rem;line-height:1.6;white-space:pre-wrap">{verif_notes}</div>'
            if verif_notes else
            '<div style="margin-top:10px;color:#5E6670;font-size:0.83rem">Verification notes not yet available.</div>'
        )
        # Informational note: checklist vs agent decision (no override)
        if missing_docs and verif_result == "passed":
            notes_block += (
                f'<div style="margin-top:10px;background:#eff6ff;border:1px solid #bfdbfe;border-left:3px solid #3b82f6;'
                f'border-radius:8px;padding:8px 12px;color:#1e40af;font-size:0.78rem">'
                f'ℹ {docs_matched}/{len(REQUIRED_DOCS)} document types detected by filename. '
                f'Missing by name: {", ".join(missing_docs)}. '
                f'Agent verified document content — checklist reflects uploaded filenames only.</div>'
            )
        st.markdown(
            f'<div style="background:#F3F6F8;border:1px solid {vc}44;border-left:4px solid {vc};border-radius:12px;padding:18px 22px">'
            f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:4px">'
            f'<div style="color:#5E6670;font-size:0.82rem">Agent Verification</div>{badge_html}'
            f'</div>{notes_block}</div>',
            unsafe_allow_html=True,
        )

    # ── Demand Letter Panel ─────────────────────────────────────────────────────
    demand_letter = agent_state.get("demand_letter", "") or ""
    insurer_response = agent_state.get("insurer_response", "") or ""
    insurer_responded = agent_state.get("insurer_responded", False)
    deadline_day = agent_state.get("insurer_deadline_day", None)
    current_day = agent_state.get("simulated_day", row.simulated_day)

    if demand_letter or stage in ("insurance", "closed"):
        st.markdown('<p style="color:#5E6670;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;margin-top:24px;margin-bottom:10px">DEMAND LETTER & INSURANCE</p>', unsafe_allow_html=True)
        resp_badge = (
            f'<span style="background:#10b981;color:white;padding:2px 10px;border-radius:9999px;font-size:0.78rem;font-weight:600">Response Received</span>'
            if insurer_responded else
            f'<span style="background:#f59e0b;color:white;padding:2px 10px;border-radius:9999px;font-size:0.78rem;font-weight:600">Awaiting Response</span>'
        )
        meta_parts = [resp_badge]
        if deadline_day:
            meta_parts.append(f'<span style="color:#5E6670;font-size:0.78rem">Insurer deadline: Day {deadline_day}</span>')
        if current_day:
            meta_parts.append(f'<span style="color:#5E6670;font-size:0.78rem">Currently: Day {current_day}</span>')

        st.markdown(
            f'<div style="background:#F3F6F8;border:1px solid #8b5cf644;border-left:4px solid #8b5cf6;border-radius:12px;padding:16px 22px;margin-bottom:8px">'
            f'<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">{" &nbsp;".join(meta_parts)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if demand_letter:
            with st.expander("📋 View AI-Generated Demand Letter"):
                st.markdown(
                    f'<div style="background:#F3F6F8;border-radius:8px;padding:16px 20px;color:#1B1F23;font-size:0.85rem;line-height:1.8;white-space:pre-wrap;font-family:Georgia,serif">{demand_letter}</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown('<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;padding:12px 16px;color:#0A66C2;font-size:0.83rem">Demand letter not yet generated.</div>', unsafe_allow_html=True)

        if insurer_response:
            with st.expander("📨 View Insurer Response"):
                st.markdown(
                    f'<div style="background:#F3F6F8;border-radius:8px;padding:16px 20px;color:#1B1F23;font-size:0.85rem;line-height:1.8;white-space:pre-wrap">{insurer_response}</div>',
                    unsafe_allow_html=True,
                )

    # ── Agent Activity Log ─────────────────────────────────────────────────────
    status_history = agent_state.get("status_history", []) or []
    stage_events_log = events  # from DB

    def _compress_log(entries: list) -> list:
        """Collapse runs of same-prefix entries into one ranged summary."""
        compressed = []
        i = 0
        while i < len(entries):
            e0 = entries[i]
            note0 = e0.get("note", str(e0)) if isinstance(e0, dict) else str(e0)
            prefix = note0[:38]
            j = i + 1
            while j < len(entries):
                ej = entries[j]
                nj = ej.get("note", str(ej)) if isinstance(ej, dict) else str(ej)
                if nj[:38] == prefix:
                    j += 1
                else:
                    break
            if j - i > 1:
                d_first = entries[i].get("day", "?") if isinstance(entries[i], dict) else "?"
                d_last = entries[j - 1].get("day", "?") if isinstance(entries[j - 1], dict) else "?"
                summary = f"{note0}  ×{j - i} (Day {d_last}–{d_first})"
                collapsed = {**entries[i], "note": summary} if isinstance(entries[i], dict) else summary
                compressed.append(collapsed)
            else:
                compressed.append(entries[i])
            i = j
        return compressed

    has_activity = status_history or stage_events_log
    if has_activity:
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:26px;margin-bottom:10px">AGENT ACTIVITY LOG</p>', unsafe_allow_html=True)
        log_items = []

        if status_history:
            for entry in _compress_log(list(reversed(status_history)))[:15]:
                if isinstance(entry, dict):
                    day = entry.get("day", "?")
                    note = entry.get("note", str(entry))
                    ent_stage = entry.get("stage", "")
                elif isinstance(entry, str):
                    day = "—"
                    note = entry
                    ent_stage = ""
                else:
                    day = "—"
                    note = str(entry)
                    ent_stage = ""

                ec = STAGE_COLORS.get(ent_stage, "#3b82f6")
                log_items.append(
                    f'<div style="display:flex;gap:12px;align-items:flex-start;padding:8px 0;border-bottom:1px solid #EFF2F5">'
                    f'<div style="display:flex;flex-direction:column;align-items:center;gap:2px;flex-shrink:0">'
                    f'<div style="width:8px;height:8px;border-radius:50%;background:{ec}"></div>'
                    f'<div style="color:#0A66C2;font-size:0.7rem;white-space:nowrap">Day {day}</div>'
                    f'</div>'
                    f'<div style="color:#1B1F23;font-size:0.82rem;line-height:1.5">{note}</div>'
                    f'</div>'
                )
        elif stage_events_log:
            for e in stage_events_log:
                ec = STAGE_COLORS.get(e.stage, "#555")
                duration = f"Day {e.entered_day} → Day {e.exited_day}" if e.exited_day else f"Day {e.entered_day} → present"
                log_items.append(
                    f'<div style="display:flex;gap:12px;align-items:center;padding:8px 0;border-bottom:1px solid #EFF2F5">'
                    f'<div style="width:8px;height:8px;border-radius:50%;background:{ec};flex-shrink:0"></div>'
                    f'<div style="font-size:0.84rem;color:#1B1F23;font-weight:600">{e.stage.replace("_"," ").title()}</div>'
                    f'<div style="font-size:0.78rem;color:#5E6670;margin-left:auto">{duration}</div>'
                    f'</div>'
                )

        if log_items:
            st.markdown(
                f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:14px 20px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">{"".join(log_items)}</div>',
                unsafe_allow_html=True,
            )

