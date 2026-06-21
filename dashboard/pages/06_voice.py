"""CaseFlow — Voice Intake (Whisper STT → LangGraph agent)."""
import os
import sys
import re
import json
import uuid
import threading
import tempfile
from datetime import datetime, date
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from auth import check_auth, render_sidebar, render_brand_header

import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")
UPLOAD_ROOT = Path(__file__).parent.parent.parent / "uploads"

st.set_page_config(page_title="Voice Intake — CaseFlow", layout="wide", page_icon="🎙")

CSS = """<style>
#MainMenu,footer,header{visibility:hidden}[data-testid="stSidebarNav"]{display:none !important}
.stApp{background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E2E8F0;box-shadow:2px 0 16px rgba(0,0,0,0.06)}
section[data-testid="stSidebar"] *{color:#1B1F23 !important}
h1{color:#0F172A !important;font-weight:800 !important;letter-spacing:-0.03em !important;font-size:1.6rem !important}h2{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important;font-size:1.3rem !important}h3,h4{color:#0F172A !important;font-weight:700 !important;letter-spacing:-0.02em !important}
.stMarkdown p{color:#64748B}
div.stTextArea textarea,div.stTextInput input{background:#FFFFFF !important;color:#0F172A !important;border:1.5px solid #CBD5E1 !important;border-radius:9px !important;box-shadow:0 1px 2px rgba(0,0,0,0.04) !important;font-size:0.875rem !important}
div.stSelectbox>div>div{background:#F3F6F8 !important;border:1px solid #E2E8F0 !important;color:#1B1F23 !important;border-radius:8px !important}
div[data-testid="stDateInput"]>div>input{background:#F3F6F8 !important;color:#1B1F23 !important;border:1px solid #E2E8F0 !important;border-radius:8px !important}
label[data-baseweb]{color:#5E6670 !important;font-size:0.82rem !important}
div.stButton>button{background:linear-gradient(135deg,#0A66C2,#0052A3);color:#FFFFFF;border:none;border-radius:9px;font-weight:600;font-size:0.875rem;letter-spacing:0.01em;box-shadow:0 2px 8px rgba(10,102,194,0.3);transition:all 0.15s ease}
div.stButton>button:hover{background:linear-gradient(135deg,#004182,#002D6B);box-shadow:0 4px 16px rgba(10,102,194,0.45);transform:translateY(-1px)}
div.stButton>button:focus{outline:none !important;box-shadow:0 2px 8px rgba(10,102,194,0.3) !important}
div[data-testid="stFileUploader"]{background:#F8FAFC !important;border:2px dashed #CBD5E1 !important;border-radius:10px !important;padding:8px !important}
div[data-testid="stFileUploader"] label{color:#5E6670 !important}
div.stRadio>div{gap:8px}
div.stRadio label{color:#1B1F23 !important}
</style>"""

STAGE_COLORS = {
    "intake": "#3b82f6", "doc_collection": "#f59e0b", "verification": "#ef4444",
    "insurance": "#8b5cf6", "closed": "#10b981", "escalated": "#f43f5e",
}

AUDIO_TYPES = ["wav", "mp3", "m4a", "ogg", "mp4", "webm"]
ACCEPTED_TYPES = ["pdf", "png", "jpg", "jpeg", "docx", "doc"]

FILE_ICONS = {
    "pdf": "📄", "png": "🖼️", "jpg": "🖼️", "jpeg": "🖼️",
    "docx": "📝", "doc": "📝",
}

SAMPLE_INTAKES = {
    "🚗 Car accident": (
        "The client was rear-ended at a red light on April 12, 2024 by a negligent driver. "
        "She suffered a herniated disc at L4-L5 and soft tissue damage to her neck. "
        "Emergency room visit, followed by 8 weeks of physical therapy. "
        "Total medical expenses so far: $34,500. She is still experiencing chronic pain and cannot return to work."
    ),
    "🏪 Slip & fall": (
        "The client slipped on an unmarked wet floor inside a supermarket on March 3, 2024. "
        "He fractured his right wrist and sustained a concussion. Surgery was required to set the wrist. "
        "Lost 6 weeks of work as a carpenter. Medical bills total $28,000, lost wages approx $12,000."
    ),
    "🏗️ Workplace injury": (
        "The client was injured on a construction site on February 20, 2024 when scaffolding collapsed "
        "due to improper assembly by the general contractor. He suffered two broken ribs and a punctured lung. "
        "Hospitalized for 11 days. Total medical costs: $91,000. Permanent reduced lung capacity documented by specialist."
    ),
}

REQUIRED_DOCS = [
    ("Medical Records",          ["medical_record", "medical record", "clinic_report", "discharge_summary", "doctor_note", "health_record"]),
    ("Police / Incident Report", ["police", "incident_report", "accident_report", "incident report", "police_report"]),
    ("Proof of Lost Wages",      ["wage", "salary", "pay_stub", "pay stub", "employer", "lost_income", "lost income"]),
    ("Hospital Invoice",         ["hospital_invoice", "hospital invoice", "invoice", "billing", "bill", "itemized"]),
]


def generate_case_id() -> str:
    date_part = datetime.now().strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"CF-{date_part}-{short}"


def save_uploads(case_id: str, files) -> list[str]:
    upload_dir = UPLOAD_ROOT / case_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    names = []
    for f in files:
        dest = upload_dir / f.name
        dest.write_bytes(f.read())
        names.append(f.name)
    return names


def file_chips_html(names: list[str]) -> str:
    parts = []
    for name in names:
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        icon = FILE_ICONS.get(ext, "📎")
        parts.append(
            f'<span style="display:inline-flex;align-items:center;gap:5px;background:#FFFFFF;border:1px solid #E2E8F0;'
            f'border-radius:6px;padding:4px 10px;font-size:0.78rem;color:#1B1F23;margin:2px">'
            f'{icon} {name}</span>'
        )
    return "".join(parts)


def docs_match(submitted: list[str], keywords: list[str]) -> bool:
    low = " ".join(d.lower() for d in submitted)
    return any(k in low for k in keywords)


def _regex_extract(text: str) -> dict:
    """Regex-based extraction — used in mock mode or as LLM fallback."""
    out = {}
    # Phone: 555-123-4567 / (555) 123-4567 / 5551234567
    m = re.search(r'\(?\b(\d{3})\)?[-.\s](\d{3})[-.\s](\d{4})\b', text)
    if m:
        out["phone"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # Email
    m = re.search(r'[\w.+-]+@[\w-]+\.\w+', text)
    if m:
        out["email"] = m.group(0)
    # Name: "my name is X Y", "I am X Y", "I'm X Y", "this is X Y calling"
    m = re.search(
        r"(?:my name is|i am|i'm|this is|name\s*[:\-])\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)",
        text, re.IGNORECASE,
    )
    if m:
        out["client_name"] = m.group(1).strip()
    # Date — ISO first
    m = re.search(r'\b(202\d[-/]\d{2}[-/]\d{2})\b', text)
    if m:
        out["incident_date"] = m.group(1).replace("/", "-")
    else:
        MONTHS = {"january":"01","february":"02","march":"03","april":"04","may":"05",
                  "june":"06","july":"07","august":"08","september":"09",
                  "october":"10","november":"11","december":"12"}
        m = re.search(
            r'\b(January|February|March|April|May|June|July|August|September|October|November|December)'
            r'\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?\b',
            text, re.IGNORECASE,
        )
        if m:
            month = MONTHS.get(m.group(1).lower(), "01")
            day = int(m.group(2))
            year = m.group(3) or str(datetime.now().year)
            out["incident_date"] = f"{year}-{month}-{day:02d}"
    return out


def extract_details_from_transcript(text: str) -> dict:
    """Extract name, phone, email, incident_date from transcript using Groq LLM.
    Falls back to regex when GROQ_MOCK=true or LLM call fails."""
    if os.environ.get("GROQ_MOCK", "false").lower() != "true":
        try:
            caseflow_root = str(Path(__file__).parent.parent.parent)
            if caseflow_root not in sys.path:
                sys.path.insert(0, caseflow_root)
            from caseflow.llm import call as llm_call
            prompt = (
                "Extract client information from the legal intake transcript below.\n"
                "Return ONLY valid JSON with these exact keys (use null if not found):\n"
                '{"client_name": "full name or null", '
                '"phone": "phone as XXX-XXX-XXXX or null", '
                '"email": "email or null", '
                '"incident_date": "date as YYYY-MM-DD or null"}\n\n'
                f"Transcript:\n{text}"
            )
            raw = llm_call(
                prompt,
                system_prompt="You are a legal intake data extractor. Return only valid JSON, no explanation.",
                temperature=0,
            )
            # Strip markdown code fences if present
            raw = re.sub(r"```(?:json)?", "", raw).strip().strip("`")
            data = json.loads(raw)
            return {k: v for k, v in data.items() if v and v != "null"}
        except Exception:
            pass  # Fall through to regex
    return _regex_extract(text)


@st.cache_resource
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True)


@st.cache_resource
def load_whisper_model():
    import whisper
    return whisper.load_model("base")


def transcribe_audio(audio_bytes: bytes, suffix: str = ".wav") -> str:
    model = load_whisper_model()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name
    try:
        result = model.transcribe(tmp_path, language="en", fp16=False)
        return result["text"].strip()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def run_case_async(
    case_id: str, intake_text: str, client_name: str,
    phone: str, email: str, incident_date: str,
    initial_docs: list[str],
    db_url: str, result_store: dict,
):
    try:
        os.environ["DATABASE_URL"] = db_url
        from caseflow.graph import build_graph_with_postgres
        from caseflow.schema import initial_state
        from caseflow.db import get_engine as _get_eng, create_all_tables, upsert_case

        eng = _get_eng(db_url)
        create_all_tables(eng)
        graph = build_graph_with_postgres(db_url)
        config = {"configurable": {"thread_id": case_id}}
        state = initial_state(
            case_id=case_id, intake_text=intake_text,
            client_name=client_name, phone=phone, email=email,
            incident_date=incident_date, simulated_day=0,
        )
        if initial_docs:
            state["documents_received"] = initial_docs
        result = graph.invoke(state, config=config)
        upsert_case({**result, "phone": phone, "email": email, "incident_date": incident_date}, eng)
        result_store["result"] = result
        result_store["error"] = None
    except Exception as exc:
        result_store["result"] = None
        result_store["error"] = str(exc)


def continue_case_async(case_id: str, update: dict, db_url: str, result_store: dict):
    try:
        os.environ["DATABASE_URL"] = db_url
        from caseflow.graph import build_graph_with_postgres
        from caseflow.db import upsert_case, get_engine as _get_eng
        graph = build_graph_with_postgres(db_url)
        config = {"configurable": {"thread_id": case_id}}
        result = graph.invoke(update, config=config)
        if result:
            upsert_case(result, _get_eng(db_url))
        result_store["result"] = result
        result_store["error"] = None
    except Exception as exc:
        result_store["result"] = None
        result_store["error"] = str(exc)


st.markdown(CSS, unsafe_allow_html=True)
user = check_auth(allowed_roles=['admin', 'client'])
render_sidebar(user)

render_brand_header("Voice Intake", "Transcribe and submit via audio")

# ── Header ─────────────────────────────────────────────────────────────────────
st.markdown("## 🎙 Voice Intake")
st.markdown('<p style="color:#0A66C2;font-size:0.85rem;margin-top:-10px;margin-bottom:20px">Speak the incident — Whisper transcribes it — the same LangGraph agent processes it</p>', unsafe_allow_html=True)

# ── Architecture callout ────────────────────────────────────────────────────────
st.markdown(
    '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:18px 24px;margin-bottom:24px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
    '<div style="display:flex;gap:16px;align-items:center;flex-wrap:wrap">'
    '<div style="text-align:center;min-width:80px">'
    '<div style="font-size:1.6rem">🎙</div>'
    '<div style="color:#94A3B8;font-size:0.7rem;margin-top:3px">Voice Input</div>'
    '</div>'
    '<div style="color:#CBD5E1;font-size:1.2rem;font-weight:600">→</div>'
    '<div style="text-align:center;min-width:100px">'
    '<div style="font-size:1rem;color:#1B1F23;font-weight:600;font-family:monospace">openai-whisper</div>'
    '<div style="color:#94A3B8;font-size:0.7rem;margin-top:3px">base model, local, no API</div>'
    '</div>'
    '<div style="color:#CBD5E1;font-size:1.2rem;font-weight:600">→</div>'
    '<div style="text-align:center;min-width:90px">'
    '<div style="font-size:1.6rem">📝</div>'
    '<div style="color:#94A3B8;font-size:0.7rem;margin-top:3px">Transcription</div>'
    '</div>'
    '<div style="color:#CBD5E1;font-size:1.2rem;font-weight:600">→</div>'
    '<div style="text-align:center;min-width:120px">'
    '<div style="font-size:1rem;color:#8b5cf6;font-weight:600;font-family:monospace">LangGraph Agent</div>'
    '<div style="color:#94A3B8;font-size:0.7rem;margin-top:3px">5-stage, crash-safe</div>'
    '</div>'
    '<div style="color:#CBD5E1;font-size:1.2rem;font-weight:600">→</div>'
    '<div style="text-align:center;min-width:80px">'
    '<div style="font-size:1.6rem">📊</div>'
    '<div style="color:#94A3B8;font-size:0.7rem;margin-top:3px">Case in Postgres</div>'
    '</div>'
    '</div>'
    '</div>',
    unsafe_allow_html=True,
)

voice_col, form_col, info_col = st.columns([2, 3, 2])

# ── Step 1: Audio capture ──────────────────────────────────────────────────────
with voice_col:
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">STEP 1 — RECORD OR UPLOAD AUDIO</p>', unsafe_allow_html=True)

    audio_bytes = None
    audio_suffix = ".wav"

    # ── Option A: Live microphone recording ───────────────────────────────────
    st.markdown(
        '<div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;'
        'padding:10px 14px;margin-bottom:10px">'
        '<div style="color:#1d4ed8;font-size:0.75rem;font-weight:700;text-transform:uppercase;'
        'letter-spacing:0.08em;margin-bottom:6px">🎙 OPTION A — RECORD LIVE</div>'
        '<div style="color:#64748B;font-size:0.75rem;margin-bottom:8px">'
        'Click the microphone below to start recording. Click again to stop.</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    recorded = None
    if hasattr(st, "audio_input"):
        recorded = st.audio_input("Record your statement", label_visibility="collapsed")
        if recorded:
            audio_bytes = recorded.read()
            audio_suffix = ".wav"
    else:
        st.markdown('<p style="color:#f59e0b;font-size:0.78rem">Live recording requires Streamlit ≥ 1.37. Use upload below.</p>', unsafe_allow_html=True)

    # ── Option B: Upload audio file ───────────────────────────────────────────
    st.markdown(
        '<div style="margin-top:12px;background:#f8fafc;border:1px solid #E2E8F0;border-radius:10px;'
        'padding:10px 14px">'
        '<div style="color:#475569;font-size:0.75rem;font-weight:700;text-transform:uppercase;'
        'letter-spacing:0.08em;margin-bottom:6px">📁 OPTION B — UPLOAD AUDIO FILE</div>'
        '<div style="color:#64748B;font-size:0.75rem;margin-bottom:6px">'
        'WAV, MP3, M4A, OGG — 200MB max</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    uploaded_audio = st.file_uploader(
        "Upload audio", type=AUDIO_TYPES, label_visibility="collapsed", key="voice_audio_upload",
    )
    if uploaded_audio and not audio_bytes:
        audio_bytes = uploaded_audio.read()
        ext = uploaded_audio.name.rsplit(".", 1)[-1].lower()
        audio_suffix = f".{ext}"
        st.audio(audio_bytes, format=f"audio/{ext}")

    if audio_bytes:
        st.markdown(
            f'<div style="background:#ecfdf5;border:1px solid #bbf7d0;border-radius:8px;'
            f'padding:8px 14px;margin-top:10px">'
            f'<span style="color:#065f46;font-size:0.82rem;font-weight:600">'
            f'✓ Audio ready — {len(audio_bytes)//1024} KB — ready to transcribe</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    transcribe_btn = st.button("🎙 Transcribe Audio", use_container_width=True, disabled=(audio_bytes is None))

    if transcribe_btn and audio_bytes:
        with st.spinner("Transcribing with Whisper base model…"):
            try:
                text = transcribe_audio(audio_bytes, audio_suffix)
                st.session_state.voice_transcription = text
                st.session_state["voice_narrative_edit"] = text  # drive the text area widget
            except ImportError:
                st.error("openai-whisper not installed. Run: `pip install openai-whisper`")
                text = None
            except Exception as exc:
                st.error(f"Transcription error: {exc}")
                text = None

        if text:
            with st.spinner("Extracting client details from transcript…"):
                extracted = extract_details_from_transcript(text)
            if extracted:
                if extracted.get("client_name"):
                    st.session_state["voice_name"] = extracted["client_name"]
                if extracted.get("phone"):
                    st.session_state["voice_phone"] = extracted["phone"]
                if extracted.get("email"):
                    st.session_state["voice_email"] = extracted["email"]
                if extracted.get("incident_date"):
                    try:
                        st.session_state["voice_date"] = date.fromisoformat(extracted["incident_date"])
                    except Exception:
                        pass
                st.session_state["voice_auto_extracted"] = list(extracted.keys())
            st.rerun()

    st.markdown(
        '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:14px 16px;margin-top:16px;box-shadow:0 1px 3px rgba(0,0,0,0.06)">'
        '<div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:10px">TIPS FOR BEST RESULTS</div>'
        '<div style="color:#64748B;font-size:0.8rem;line-height:1.7">'
        '• Speak clearly at a normal pace<br>'
        '• Include: what happened, when, injuries, medical treatment<br>'
        '• Mention any estimated costs if known<br>'
        '• WAV or MP3 give best accuracy<br>'
        '• Model runs locally — no audio sent to cloud'
        '</div></div>',
        unsafe_allow_html=True,
    )

# ── Step 2: Review + Submit ────────────────────────────────────────────────────
with form_col:
    # Case ID
    if "voice_case_id" not in st.session_state:
        st.session_state.voice_case_id = generate_case_id()

    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:6px">CASE ID</p>', unsafe_allow_html=True)
    id_col, regen_col = st.columns([3, 1])
    with id_col:
        st.text_input("case_id_v", value=st.session_state.voice_case_id, label_visibility="collapsed", disabled=True)
    with regen_col:
        if st.button("🔄 New ID", use_container_width=True, key="voice_regen"):
            st.session_state.voice_case_id = generate_case_id()
            st.rerun()

    # Quick fill
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">QUICK FILL — SAMPLE CASES</p>', unsafe_allow_html=True)
    sample_cols = st.columns(3)
    for i, (label, sample_text) in enumerate(SAMPLE_INTAKES.items()):
        with sample_cols[i]:
            if st.button(label, key=f"voice_sample_{i}", use_container_width=True):
                st.session_state.voice_transcription = sample_text
                st.session_state["voice_narrative_edit"] = sample_text
                st.session_state.voice_case_id = generate_case_id()
                st.rerun()

    # Transcription text area
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">STEP 2 — REVIEW TRANSCRIPTION & CLIENT DETAILS</p>', unsafe_allow_html=True)
    intake_text = st.text_area(
        "Transcribed intake",
        value=st.session_state.get("voice_transcription", ""),
        placeholder="Transcription will appear here after clicking 'Transcribe Audio'.\n\nYou can also type or paste directly if you prefer.",
        height=160,
        label_visibility="collapsed",
        key="voice_narrative_edit",
    )
    if intake_text != st.session_state.get("voice_transcription", ""):
        st.session_state.voice_transcription = intake_text

    # Auto-extracted banner
    auto_fields = st.session_state.get("voice_auto_extracted", [])
    if auto_fields:
        FIELD_LABELS = {"client_name": "Name", "phone": "Phone", "email": "Email", "incident_date": "Date"}
        detected = " &nbsp;·&nbsp; ".join(f'<strong>{FIELD_LABELS.get(f, f)}</strong>' for f in auto_fields)
        st.markdown(
            f'<div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;'
            f'padding:10px 16px;margin-bottom:10px;display:flex;align-items:center;gap:10px">'
            f'<span style="font-size:1.1rem">🎯</span>'
            f'<div style="font-size:0.82rem;color:#1d4ed8">'
            f'Auto-filled from voice: {detected}<br>'
            f'<span style="color:#64748B;font-size:0.76rem">Review and correct below before submitting</span>'
            f'</div></div>',
            unsafe_allow_html=True,
        )

    # Client info
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">CLIENT INFORMATION</p>', unsafe_allow_html=True)
    name_col, phone_col = st.columns(2)
    with name_col:
        client_name = st.text_input("Client Full Name *", placeholder="e.g. Maria Santos", key="voice_name")
    with phone_col:
        client_phone = st.text_input("Phone Number", placeholder="e.g. 555-123-4567", key="voice_phone")

    email_col, date_col = st.columns(2)
    with email_col:
        client_email = st.text_input("Email Address", placeholder="e.g. client@email.com", key="voice_email")
    with date_col:
        incident_date = st.date_input("Incident Date", value=None, max_value=date.today(), key="voice_date")

    # Initial doc upload
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">ATTACH INITIAL DOCUMENTS <span style="color:#0A66C2;font-weight:400;text-transform:none;letter-spacing:0">(optional)</span></p>', unsafe_allow_html=True)
    initial_uploads = st.file_uploader(
        "Attach documents", accept_multiple_files=True, type=ACCEPTED_TYPES,
        label_visibility="collapsed", key="voice_uploads",
        help="Upload medical records, police reports, or photos.",
    )
    if initial_uploads:
        chips = file_chips_html([f.name for f in initial_uploads])
        st.markdown(f'<div style="margin-top:6px">{chips}</div>', unsafe_allow_html=True)

    # Run mode
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">RUN MODE</p>', unsafe_allow_html=True)
    mode = st.selectbox("mode", options=["Mock (instant, no API call)", "Live (uses Groq API)"], label_visibility="collapsed", index=0, key="voice_mode")
    use_mock = "Mock" in mode

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    submit_btn = st.button("🚀 Submit Voice Case", use_container_width=True)

    if submit_btn:
        narrative = (intake_text or "").strip()
        name = (client_name or "").strip()
        case_id = st.session_state.voice_case_id

        if not name:
            st.error("Client name is required.")
        elif not narrative or len(narrative) < 20:
            st.error("Transcription too short (< 20 chars). Record audio and transcribe, or type the narrative.")
        else:
            if use_mock:
                os.environ["GROQ_MOCK"] = "true"
            else:
                os.environ.pop("GROQ_MOCK", None)

            idate_str = incident_date.isoformat() if incident_date else ""
            saved_docs = save_uploads(case_id, initial_uploads) if initial_uploads else []

            with st.spinner(f"Running CaseFlow agent on {case_id}…"):
                result_store: dict = {}
                t = threading.Thread(
                    target=run_case_async,
                    args=(case_id, narrative, name, client_phone.strip(), client_email.strip(), idate_str, saved_docs, DATABASE_URL, result_store),
                    daemon=True,
                )
                t.start()
                t.join(timeout=120)

            if result_store.get("error"):
                st.error(f"Agent error: {result_store['error']}")
            elif result_store.get("result"):
                res = result_store["result"]
                stage = res.get("current_stage", "unknown")
                color = STAGE_COLORS.get(stage, "#888")
                actual_name = res.get("client_name") or name
                day = res.get("simulated_day", 0)
                esc_reason = res.get("escalation_reason", "")
                doc_count = len(res.get("documents_received", []))

                st.success(f"✅ Voice case **{case_id}** submitted for **{actual_name}**!")
                badge = f'<span style="background:{color};color:white;padding:3px 12px;border-radius:9999px;font-size:0.82rem;font-weight:600">{stage}</span>'
                contact_parts = []
                if client_phone.strip(): contact_parts.append(f'📞 {client_phone.strip()}')
                if client_email.strip(): contact_parts.append(f'✉ {client_email.strip()}')
                if idate_str: contact_parts.append(f'📅 {idate_str}')
                contact_html = f'<div style="color:#64748B;font-size:0.78rem;margin-top:4px">{" &nbsp;·&nbsp; ".join(contact_parts)}</div>' if contact_parts else ""
                esc_block = f'<div style="margin-top:12px;background:#fff5f5;border:1px solid #fecaca;border-radius:8px;padding:8px 12px;color:#f43f5e;font-size:0.82rem"><strong>Escalation:</strong> {esc_reason}</div>' if esc_reason else ""
                docs_block = f'<div style="margin-top:10px">{file_chips_html(saved_docs)}</div>' if saved_docs else ""

                st.markdown(
                    f'<div style="background:#FFFFFF;border:1px solid {color}44;border-left:4px solid {color};border-radius:14px;padding:20px 24px;margin-top:16px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
                    f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">'
                    f'<div><div style="color:#1E293B;font-size:1rem;font-weight:700">{actual_name}</div>'
                    f'<div style="color:#94A3B8;font-size:0.82rem;margin-top:2px">{case_id}</div>'
                    f'{contact_html}</div>{badge}</div>'
                    f'<div style="display:flex;gap:24px;font-size:0.85rem">'
                    f'<div><span style="color:#94A3B8">Stage</span><br><strong style="color:{color}">{stage}</strong></div>'
                    f'<div><span style="color:#94A3B8">Simulated Day</span><br><strong style="color:#8b5cf6">Day {day}</strong></div>'
                    f'<div><span style="color:#94A3B8">Documents</span><br><strong style="color:#1E293B">{doc_count} received</strong></div>'
                    f'<div><span style="color:#94A3B8">Verification</span><br><strong style="color:#1E293B">{res.get("verification_result") or "pending"}</strong></div>'
                    f'</div>{docs_block}{esc_block}'
                    f'<div style="margin-top:14px;background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:8px 12px;color:#1d4ed8;font-size:0.78rem">'
                    f'&#128269; Track: go to <strong>🔍 Track Case</strong> and enter <strong style="font-family:monospace">{case_id}</strong></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                st.session_state.voice_case_id = generate_case_id()
                st.session_state.voice_transcription = ""
                st.session_state["voice_narrative_edit"] = ""
                st.session_state.pop("voice_auto_extracted", None)
            else:
                st.warning("Agent timed out. Check the Pipeline page.")

# ── Info column ────────────────────────────────────────────────────────────────
with info_col:
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">HOW IT WORKS</p>', unsafe_allow_html=True)
    steps = [
        ("#3b82f6", "1. Intake", "AI extracts client details and sets a 14-day document deadline."),
        ("#f59e0b", "2. Document Collection", "Agent waits for documents. Sends reminder at day 7. Escalates if deadline passes."),
        ("#ef4444", "3. Verification", "AI reviews documents against legal checklist. Flags incomplete or inconsistent files."),
        ("#8b5cf6", "4. Insurance Coordination", "AI drafts demand letter. Waits up to 30 days for insurer response."),
        ("#10b981", "5. Closed", "Settlement confirmed. Case archived."),
        ("#f43f5e", "⚠ Escalation", "Deadline miss or verification failure routes to attorney review queue."),
    ]
    step_items = "".join(
        f'<div style="margin-bottom:12px"><span style="color:{c};font-weight:600">{title}</span><br>'
        f'<span style="color:#64748B;font-size:0.82rem">{desc}</span></div>'
        for c, title, desc in steps
    )
    st.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:20px 22px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">{step_items}</div>', unsafe_allow_html=True)

    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:20px;margin-bottom:8px">MODES</p>', unsafe_allow_html=True)
    st.markdown(
        '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:16px 20px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
        '<div style="color:#64748B;font-size:0.82rem;line-height:1.7">'
        '<span style="color:#f59e0b;font-weight:600">Mock mode</span> — instant, no API needed. Great for testing.<br><br>'
        '<span style="color:#3b82f6;font-weight:600">Live mode</span> — calls <span style="color:#8b5cf6">llama-3.3-70b</span> on Groq.'
        '</div></div>',
        unsafe_allow_html=True,
    )

# ── Continue a Case ────────────────────────────────────────────────────────────
st.markdown("<hr style='border-color:#E2E8F0;margin:32px 0 24px'>", unsafe_allow_html=True)
st.markdown("## ▶ Continue an Existing Case")
st.markdown('<p style="color:#0A66C2;font-size:0.85rem;margin-top:-10px;margin-bottom:20px">Add documents or submit an insurer response to a case already running</p>', unsafe_allow_html=True)

cont_left, cont_right = st.columns([3, 2])

with cont_left:
    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:6px">SELECT CASE</p>', unsafe_allow_html=True)

    try:
        engine = get_engine()
        with engine.connect() as conn:
            active_rows = conn.execute(text(
                "SELECT case_id, client_name, current_stage FROM cases "
                "WHERE current_stage NOT IN ('closed') ORDER BY updated_at DESC LIMIT 30"
            )).fetchall()
        case_options = [f"{r.case_id} — {r.client_name or '?'} [{r.current_stage}]" for r in active_rows]
        case_map = {f"{r.case_id} — {r.client_name or '?'} [{r.current_stage}]": r.case_id for r in active_rows}
    except Exception:
        case_options = []
        case_map = {}

    if case_options:
        selected_label = st.selectbox("case_select_v", options=["— pick a case —"] + case_options, label_visibility="collapsed")
        cont_case_id = case_map.get(selected_label, "")
        if cont_case_id:
            st.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:6px;padding:6px 14px;font-family:monospace;color:#3b82f6;font-size:0.82rem;margin-bottom:8px">{cont_case_id}</div>', unsafe_allow_html=True)
        else:
            cont_case_id = st.text_input("Or type Case ID manually", placeholder="CF-20240621-XXXXXX", label_visibility="collapsed", key="voice_cont_manual")
    else:
        cont_case_id = st.text_input("Case ID", placeholder="CF-20240621-XXXXXX", label_visibility="collapsed", key="voice_cont_id")

    st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">ACTION</p>', unsafe_allow_html=True)
    action = st.radio("action_v", options=["📄 Add Documents", "📨 Submit Insurer Response"], label_visibility="collapsed", horizontal=True)

    if action == "📄 Add Documents":
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">UPLOAD DOCUMENTS</p>', unsafe_allow_html=True)
        uploaded_docs = st.file_uploader(
            "Upload documents", accept_multiple_files=True, type=ACCEPTED_TYPES,
            label_visibility="collapsed", key="voice_continue_uploads",
        )
        if uploaded_docs:
            chips = file_chips_html([f.name for f in uploaded_docs])
            st.markdown(f'<div style="margin:6px 0 8px">{chips}</div>', unsafe_allow_html=True)

        st.markdown('<p style="color:#0A66C2;font-size:0.75rem;margin-top:6px;margin-bottom:4px">Or type document names manually (if files already on file):</p>', unsafe_allow_html=True)
        manual_docs = st.text_input("manual_docs_v", label_visibility="collapsed", placeholder="Medical Records, Police Report, Hospital Invoice")
        insurer_input = ""
    else:
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:14px;margin-bottom:6px">INSURER RESPONSE</p>', unsafe_allow_html=True)
        insurer_input = st.text_area("insurer_resp_v", label_visibility="collapsed", placeholder="Paste the insurer's response or describe the outcome…", height=120)
        uploaded_docs = []
        manual_docs = ""

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    continue_btn = st.button("▶ Continue Case", use_container_width=True, key="voice_continue_btn")

    if continue_btn:
        cid = (cont_case_id or "").strip()
        if not cid:
            st.error("Select or enter a Case ID.")
        elif action == "📄 Add Documents":
            doc_names = []
            if uploaded_docs:
                doc_names = save_uploads(cid, uploaded_docs)
            if manual_docs.strip():
                doc_names += [d.strip() for d in manual_docs.split(",") if d.strip()]
            if not doc_names:
                st.error("Upload at least one document or enter document names.")
            else:
                with st.spinner(f"Sending {len(doc_names)} document(s) to {cid}…"):
                    rs: dict = {}
                    t = threading.Thread(target=continue_case_async, args=(cid, {"documents_received": doc_names}, DATABASE_URL, rs), daemon=True)
                    t.start()
                    t.join(timeout=120)
                if rs.get("error"):
                    st.error(f"Error: {rs['error']}")
                elif rs.get("result"):
                    new_stage = rs["result"].get("current_stage", "unknown")
                    sc = STAGE_COLORS.get(new_stage, "#888")
                    st.success(f"✅ {len(doc_names)} document(s) submitted.")
                    chips = file_chips_html(doc_names)
                    st.markdown(f'<div style="margin:6px 0">{chips}</div>', unsafe_allow_html=True)
                    st.markdown(f'<span style="background:{sc};color:white;padding:3px 12px;border-radius:9999px;font-size:0.82rem;font-weight:600">{new_stage}</span>', unsafe_allow_html=True)
                else:
                    st.warning("Agent timed out. Check Pipeline page.")
        else:
            if not insurer_input.strip():
                st.error("Enter the insurer response text.")
            else:
                with st.spinner(f"Submitting insurer response for {cid}…"):
                    rs: dict = {}
                    t = threading.Thread(target=continue_case_async, args=(cid, {"insurer_responded": True, "insurer_response": insurer_input.strip()}, DATABASE_URL, rs), daemon=True)
                    t.start()
                    t.join(timeout=120)
                if rs.get("error"):
                    st.error(f"Error: {rs['error']}")
                elif rs.get("result"):
                    new_stage = rs["result"].get("current_stage", "unknown")
                    sc = STAGE_COLORS.get(new_stage, "#888")
                    st.success("✅ Insurer response submitted.")
                    st.markdown(f'<span style="background:{sc};color:white;padding:3px 12px;border-radius:9999px;font-size:0.82rem;font-weight:600">{new_stage}</span>', unsafe_allow_html=True)
                else:
                    st.warning("Agent timed out. Check Pipeline page.")

with cont_right:
    if cont_case_id:
        case_row = None
        agent_docs: list[str] = []
        agent_stage = ""
        agent_day = 0
        verif_result = ""
        esc_reason = ""

        try:
            engine = get_engine()
            with engine.connect() as conn:
                case_row = conn.execute(
                    text("SELECT case_id, client_name, current_stage, simulated_day, escalation_reason FROM cases WHERE case_id=:cid"),
                    {"cid": cont_case_id}
                ).fetchone()
            if case_row:
                agent_stage = case_row.current_stage or ""
                agent_day   = case_row.simulated_day or 0
                esc_reason  = case_row.escalation_reason or ""
        except Exception:
            pass

        try:
            sys.path.insert(0, str(Path(__file__).parent.parent.parent))
            from caseflow.checkpointer import PostgresCheckpointer
            cp = PostgresCheckpointer(DATABASE_URL)
            tup = cp.get_tuple({"configurable": {"thread_id": cont_case_id}})
            if tup and isinstance(tup.checkpoint, dict):
                ch = tup.checkpoint.get("channel_values", {})
                agent_docs   = ch.get("documents_received", []) or []
                verif_result = ch.get("verification_result", "") or ""
                if not agent_stage:
                    agent_stage = ch.get("current_stage", "") or ""
        except Exception:
            pass

        sc = STAGE_COLORS.get(agent_stage, "#888")
        client_label = case_row.client_name if case_row and case_row.client_name else cont_case_id
        stage_badge = f'<span style="background:{sc};color:#fff;padding:2px 10px;border-radius:9999px;font-size:0.74rem;font-weight:700">{agent_stage or "unknown"}</span>'
        verif_color = "#10b981" if verif_result == "passed" else ("#f43f5e" if verif_result == "failed" else "#94A3B8")
        verif_label = verif_result if verif_result else "pending"
        esc_block = (f'<div style="margin-top:8px;background:#fff5f5;border:1px solid #fecaca;border-radius:8px;'
                     f'padding:7px 12px;color:#f43f5e;font-size:0.78rem">⚠ {esc_reason}</div>') if esc_reason else ""

        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:8px">CASE SUMMARY</p>', unsafe_allow_html=True)
        st.markdown(
            f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:16px 18px;'
            f'box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03);margin-bottom:14px">'
            f'<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px">'
            f'<div><div style="font-size:0.9rem;font-weight:700;color:#1E293B">{client_label}</div>'
            f'<div style="font-size:0.72rem;color:#94A3B8;margin-top:2px;font-family:monospace">{cont_case_id}</div></div>'
            f'{stage_badge}</div>'
            f'<div style="display:flex;gap:18px;font-size:0.78rem">'
            f'<div><div style="color:#94A3B8;font-size:0.65rem;text-transform:uppercase;letter-spacing:0.08em">Day</div>'
            f'<div style="color:#8b5cf6;font-weight:700">Day {agent_day}</div></div>'
            f'<div><div style="color:#94A3B8;font-size:0.65rem;text-transform:uppercase;letter-spacing:0.08em">Docs received</div>'
            f'<div style="color:#1E293B;font-weight:700">{len(agent_docs)}</div></div>'
            f'<div><div style="color:#94A3B8;font-size:0.65rem;text-transform:uppercase;letter-spacing:0.08em">Verification</div>'
            f'<div style="color:{verif_color};font-weight:700">{verif_label}</div></div>'
            f'</div>{esc_block}</div>',
            unsafe_allow_html=True,
        )

        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:8px">DOCUMENT STATUS</p>', unsafe_allow_html=True)
        doc_items = ""
        for doc_name, keywords in REQUIRED_DOCS:
            found = docs_match(agent_docs, keywords)
            icon  = "✅" if found else "○"
            label_color = "#1E293B" if found else "#64748B"
            status_text = '<span style="color:#10b981;font-size:0.7rem;font-weight:600">Submitted</span>' if found else '<span style="color:#f59e0b;font-size:0.7rem;font-weight:600">Missing</span>'
            doc_items += (
                f'<div style="display:flex;gap:10px;padding:8px 0;border-bottom:1px solid #F1F5F9;align-items:center">'
                f'<span style="font-size:1rem;width:20px;text-align:center;flex-shrink:0">{icon}</span>'
                f'<div style="flex:1"><div style="color:{label_color};font-size:0.82rem;font-weight:600">{doc_name}</div></div>'
                f'{status_text}</div>'
            )
        if agent_docs:
            submitted_chips = "".join(
                f'<span style="display:inline-block;background:#eff6ff;color:#1d4ed8;border:1px solid #bfdbfe;'
                f'border-radius:6px;padding:2px 8px;font-size:0.7rem;margin:2px 3px 2px 0;font-family:monospace">'
                f'{d}</span>'
                for d in agent_docs
            )
            doc_items += (
                f'<div style="margin-top:10px;padding-top:8px">'
                f'<div style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;'
                f'letter-spacing:0.08em;margin-bottom:6px">FILES ON RECORD</div>'
                f'{submitted_chips}</div>'
            )
        st.markdown(
            f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:14px 18px;'
            f'box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
            f'{doc_items}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-bottom:10px">ACCEPTED DOCUMENTS</p>', unsafe_allow_html=True)
        st.markdown(
            '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:18px 20px;'
            'box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">'
            '<div style="color:#1B1F23;font-size:0.85rem;line-height:2">'
            '📄 <strong style="color:#f43f5e">PDF</strong> — Medical records, demand letters, police reports<br>'
            '🖼️ <strong style="color:#3b82f6">Images</strong> — Injury photos, accident scene (JPG, PNG)<br>'
            '📝 <strong style="color:#8b5cf6">Word docs</strong> — Statements, correspondence (DOCX)<br><br>'
            '<span style="color:#64748B;font-size:0.78rem">Files are stored securely and linked to your case. '
            'The AI verification agent will review them for completeness.</span>'
            '</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<p style="color:#94A3B8;font-size:0.65rem;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;margin-top:16px;margin-bottom:8px">REQUIRED DOCUMENTS CHECKLIST</p>', unsafe_allow_html=True)
        checklist_items = "".join(
            f'<div style="display:flex;gap:8px;padding:6px 0;border-bottom:1px solid #EFF2F5;align-items:flex-start">'
            f'<span style="color:#CBD5E1;font-size:0.9rem;margin-top:1px">○</span>'
            f'<div><div style="color:#1B1F23;font-size:0.82rem;font-weight:600">{name}</div>'
            f'<div style="color:#0A66C2;font-size:0.72rem">{note}</div></div></div>'
            for name, note in [
                ("Medical Records", "From treating physician"),
                ("Police / Incident Report", "Or photographic evidence"),
                ("Proof of Lost Wages", "Pay stubs, employer letter (if claimed)"),
                ("Hospital Invoice", "Itemized billing statement"),
            ]
        )
        st.markdown(f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:14px 20px;box-shadow:0 1px 3px rgba(0,0,0,0.06),0 4px 12px rgba(0,0,0,0.03)">{checklist_items}</div>', unsafe_allow_html=True)
