# CaseFlow ⚖️

**AI-powered legal intake agent for personal injury law firms.**

CaseFlow automates the end-to-end intake workflow — from first client contact through document collection, verification, insurance demand, and escalation — using a stateful LangGraph agent that survives crashes, handles long multi-week timelines, and knows when to hand off to a human attorney.

> **Repo:** `caseflow-agent`

---

## Two Ways to Submit a Case

CaseFlow accepts intake through **two paths** — both feed the same AI agent pipeline.

| | Text Intake | Voice Intake |
|---|---|---|
| **How** | Fill out a form with incident narrative | Record or upload audio — speak the incident |
| **Who** | Client types it themselves, or staff enters on their behalf | Client calls in, attorney records, or client uploads a voice memo |
| **Auto-fill** | Quick Fill buttons for common case types | Whisper transcribes audio → Groq LLM extracts name, phone, email, date automatically |
| **Documents** | Attach at submission time | Attach at submission time |
| **Result** | Same LangGraph agent processes the case | Same LangGraph agent processes the case |

No matter which path is used, the case enters the same pipeline: doc collection → verification → insurance demand → close or escalate.

---

## Screenshots

### Text Intake — Submit a new case by typing the incident narrative

**New case form** — client details, Quick Fill sample cases, HOW IT WORKS sidebar:

![Text Intake Form](docs/screenshots/text_intake_form.png)

**Narrative filled + documents attached** — 4 docs uploaded, Live mode selected:

![Text Intake Narrative](docs/screenshots/text_intake_narrative.png)

**Case submitted** — result card shows stage, simulated day, documents received, verification:

![Text Intake Result](docs/screenshots/text_intake_result.png)

---

### Voice Intake — Record or upload audio, fields auto-populate

**Audio options** — RECORD LIVE or UPLOAD FILE, transcript shown after Whisper runs:

![Voice Intake Audio](docs/screenshots/voice_intake_audio.png)

**Auto-extracted fields** — Groq LLM pulled name, phone, email, date from transcript:

![Voice Intake Extract](docs/screenshots/voice_intake_extract.png)

**Voice case submitted** — same result card as text intake:

![Voice Intake Result](docs/screenshots/voice_intake_result.png)

---

### Track Case — Client or attorney tracks any case by ID

**Stage journey** — pipeline steps colored when complete, current stage highlighted:

![Track Case Journey](docs/screenshots/track_case_journey.png)

**Documents + verification** — checklist of required docs, verification result, demand letter status:

![Track Case Docs](docs/screenshots/track_case_docs.png)

---

### Admin Dashboard — Live monitoring for staff

**Overview** — total cases, open escalations, stage distribution chart, recent activity feed:

![Dashboard Overview](docs/screenshots/dashboard_overview.png)

---

## The Problem It Solves

Personal injury law firms handle dozens of active cases simultaneously. Each case follows the same multi-week process:

1. Client reports an incident
2. Firm collects medical records, police reports, wage statements
3. Attorney reviews and verifies documents
4. Firm sends a demand letter to the insurer
5. Insurer responds (or doesn't — and gets escalated)

This process spans 2–8 weeks per case, involves many manual follow-ups, and is easy to drop. A human coordinator tracks deadlines, chases clients for missing documents, and flags cases that have stalled. CaseFlow replaces that coordination layer with an AI agent.

---

## How It Works

The core is a **LangGraph state machine** that processes each case through a defined pipeline. The agent:

- Reads the client's incident narrative and extracts key information
- Requests the required documents and sends reminders at deadlines
- Verifies document completeness using an LLM
- Drafts and sends a demand letter to the insurer
- Monitors the insurer's response deadline
- Escalates to an attorney queue if anything stalls or fails

Every state transition is checkpointed to Postgres, so the agent can be stopped, restarted, or crash — and it picks up from the exact point it left off, weeks into a case.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        CLIENT LAYER                         │
│                                                             │
│  ┌──────────────────┐         ┌──────────────────────────┐  │
│  │   Text Intake    │         │     Voice Intake         │  │
│  │  (03_intake.py)  │         │    (06_voice.py)         │  │
│  │                  │         │                          │  │
│  │  Type narrative  │         │  Record / upload audio   │  │
│  │  attach docs     │         │  Whisper → transcript    │  │
│  │  Quick Fill      │         │  Groq → auto-fill fields │  │
│  └────────┬─────────┘         └────────────┬─────────────┘  │
│           └──────────────┬─────────────────┘                │
└──────────────────────────┼──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      AGENT LAYER                            │
│                                                             │
│   LangGraph StateGraph (graph.py)                           │
│                                                             │
│   intake_node                                               │
│       │  LLM extracts client name, incident summary         │
│       ▼                                                     │
│   doc_collection_node                                       │
│       │  Celery reminder at day 7 (Redis queue)             │
│       │  Escalate if no docs by day 14                      │
│       ▼ (docs received)                                     │
│   verification_node                                         │
│       │  LLM checks: medical records, police report,        │
│       │  wage proof, hospital invoice present?              │
│       ▼ (passed)                                            │
│   insurance_node                                            │
│       │  LLM drafts demand letter                           │
│       │  Waits for insurer response (30-day window)         │
│       │  Escalate if no response                            │
│       ▼ (responded)                                         │
│   status_report_node → END (closed)                         │
│                                                             │
│   Any node → escalation_node → escalation_queue → attorney  │
└─────────────────────────────────────────────────────────────┘
                           │
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│   Postgres   │  │    Redis     │  │   Streamlit  │
│              │  │              │  │  Dashboard   │
│ checkpoints  │  │ Celery tasks │  │              │
│ cases        │  │ reminders    │  │ 01 Pipeline  │
│ stage_events │  │ timeouts     │  │ 02 Escalate  │
│ escalation   │  │              │  │ 03 New Case  │
│   _queue     │  └──────────────┘  │ 04 Track     │
└──────────────┘                    │ 05 Eval      │
                                    │ 06 Voice     │
                                    └──────────────┘
```

### Key design decisions

**Why LangGraph?**
Cases run over days and weeks, not seconds. LangGraph's state graph lets each node represent a real stage (doc collection, verification, insurance). The graph suspends between stages and waits for external events (client submits docs, insurer responds).

**Why a custom Postgres checkpointer?**
Every time a node completes, the full `CaseState` is serialized and written to Postgres before the next node runs. If the process dies mid-case, restart and call `graph.invoke(None, thread_id=case_id)` — it reads the last checkpoint and continues. No case is ever lost.

**Why Celery + Redis?**
Document deadlines (day 7 reminder, day 14 escalation) and insurer deadlines (day 30 escalation) need to fire at a specific simulated day, independently of the graph execution. These are fire-and-forget background jobs that write back into the case state when triggered.

**Why a SimulatedClock?**
Real deadlines take weeks. The eval harness runs 25 scenarios in seconds using `SimulatedClock` to fast-forward time without touching any business logic. The same clock runs in live mode — just at real speed.

---

## Intake Modes

CaseFlow supports **two intake paths** — both feed the same LangGraph agent.

### Text Intake

Client or attorney fills out the intake form: incident narrative, contact details, documents. Quick Fill buttons pre-load a sample case (car accident, slip & fall, workplace injury) for fast demos.

### Voice Intake

Fully hands-free intake via audio recording or file upload. No typing required.

```
Record or upload audio (WAV / MP3)
        │
        ▼
openai-whisper (runs locally)
  → transcribes speech to text
  → no audio sent to any external server
        │
        ▼
Groq llama-3.3-70b-versatile
  → parses transcript
  → extracts: client name, phone, email, incident date
  → (regex fallback when running in mock mode)
        │
        ▼
Form fields auto-populated
  → attorney reviews and edits if needed
  → attaches any initial documents
  → clicks Submit Voice Case
        │
        ▼
Same LangGraph pipeline as text intake
```

**Two audio options shown on the page:**
- **RECORD LIVE** — browser microphone, speak the incident description
- **UPLOAD AUDIO FILE** — drop a pre-recorded WAV or MP3

After transcription, a banner shows which fields were auto-extracted. All fields are editable before submission.

---

## Dashboard Pages

| Page | Who sees it | Purpose |
|---|---|---|
| Overview | Staff | Live metrics: total cases, open escalations, stage distribution chart, recent activity |
| Pipeline | Staff | Stage funnel — how many cases in each stage, avg time per stage |
| Escalations | Staff | Human review queue: see escalation reason, add notes, resolve |
| New Case | Client + Staff | Text intake form |
| Track Case | Client + Staff | Look up any case by ID — full stage journey, documents received, verification result |
| Eval Results | Staff | Run 25-scenario eval harness, see pass/fail per scenario |
| Voice Intake | Client + Staff | Audio-based intake with auto-extraction |

---

## Quick Start

### Prerequisites

- Docker (for Postgres + Redis)
- Python 3.11+
- Groq API key — free at [console.groq.com](https://console.groq.com)

### 1. Clone and set up

```bash
git clone https://github.com/your-username/caseflow-agent.git
cd caseflow-agent
```

Create a virtual environment (conda or venv):

```bash
# conda
conda create -n caseflow-env python=3.11 -y
conda activate caseflow-env

# or plain venv
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
```

Install dependencies:

```bash
pip install -e .
```

### 2. Configure environment

Copy the example env file and add your API key:

```bash
cp .env.example .env
```

Open `.env` and set:

```
GROQ_API_KEY=your_key_here
```

The other variables have working defaults for local Docker setup — no changes needed unless you run Postgres or Redis on different ports.

### 3. Start infrastructure

```bash
docker compose up -d postgres redis
```

Initialize the database schema:

```bash
python scripts/init_db.py
```

### 4. Run the dashboard

```bash
streamlit run dashboard/app.py
```

Opens at `http://localhost:8501`

> **Demo credentials** — these are hardcoded for local demo use only. Not real accounts, not connected to any auth service.

| Username | Password | Access |
|---|---|---|
| `admin` | `admin123` | Full staff dashboard — all pages |
| `client` | `client123` | Client portal — New Case, Voice Intake, Track Case |

### 5. Try a case from the CLI

```bash
# Submit a new intake
python scripts/run_case.py --case-id CASE-001 \
  --intake "Jane Doe was injured in a slip-and-fall at a grocery store on Jan 15, 2024."

# Check current status
python scripts/run_case.py --case-id CASE-001 --status

# Submit documents
python scripts/run_case.py --case-id CASE-001 \
  --add-docs "medical_records.pdf,police_report.pdf,wage_statement.pdf"

# Record insurer response
python scripts/run_case.py --case-id CASE-001 \
  --insurer-response "Settlement offer of $75,000 accepted."
```

### 6. Test crash recovery

```bash
python scripts/demo_crash.py
# Expected: "RESUME CONFIRMED ✓"
```

### 7. Run the eval harness

```bash
GROQ_MOCK=true python -m eval.harness
# Expected: 25/25 PASSED
```

`GROQ_MOCK=true` skips all LLM API calls — instant results, no API key needed for eval.

---

## Crash Recovery

The custom Postgres checkpointer writes the full `CaseState` after every node completes. If the process crashes mid-case:

```python
# First run — starts fresh
graph.invoke(initial_state, config={"configurable": {"thread_id": "CASE-001"}})

# After crash + restart — resumes from last checkpoint
graph.invoke(None, config={"configurable": {"thread_id": "CASE-001"}})
#            ^^^^ passing None means: read from checkpoint, don't restart
```

The graph finds the last saved state, determines which node ran last, and continues from the next node. A case at `insurance_node` on day 23 resumes at `insurance_node` day 23 — not from the beginning.

---

## Eval Harness

25 automated scenarios run on every change. They cover the full state space:

| Category | What it tests |
|---|---|
| Happy paths | Full close with fast/slow/partial insurer response |
| Escalation triggers | Missing docs, failed verification, insurer silence |
| Crash recovery | Resume after intake, mid-insurance, after escalation |
| Deadline logic | Doc deadline at exactly day 14, day 15, zero-day intake |
| State integrity | Demand letter content, not regenerated on resume, history appends |
| DB assertions | Escalation queue written, stage events logged |
| Concurrency | Two cases run in isolation — no state bleed |

All use `GROQ_MOCK=true`. CI fails if any scenario regresses.

---

## Human-in-the-Loop Escalation

When a case stalls — missing documents past deadline, verification failure, insurer no-show — the agent writes to `escalation_queue` and stops processing.

The **Escalations page** (`/02_escalations`) shows attorneys:
- Case ID and client name
- Stage where it stalled and the reason
- Escalation date and simulated day

Attorneys can add resolution notes and click **Resolve**. Once resolved, the case can be re-queued via CLI.

---

## Project Structure

```
caseflow-agent/
├── caseflow/                  # Core agent package
│   ├── clock.py               # SimulatedClock — fast-forwards time in tests
│   ├── schema.py              # CaseState TypedDict (full state definition)
│   ├── db.py                  # SQLAlchemy models (cases, stage_events, escalation_queue)
│   ├── checkpointer.py        # Custom Postgres checkpointer
│   ├── llm.py                 # Groq wrapper + GROQ_MOCK passthrough
│   ├── graph.py               # LangGraph StateGraph definition
│   └── nodes/                 # One file per pipeline stage
│       ├── intake.py
│       ├── doc_collection.py
│       ├── verification.py
│       ├── insurance.py
│       ├── status_report.py
│       └── escalation.py
├── worker/                    # Celery background tasks
│   ├── tasks.py               # Deadline reminders, timeout checks
│   └── celery_app.py
├── dashboard/                 # Streamlit UI
│   ├── app.py                 # Login + admin overview
│   ├── auth.py                # Shared auth, role gating, sidebar nav
│   └── pages/
│       ├── 01_pipeline.py     # Stage funnel analytics
│       ├── 02_escalations.py  # Human review queue
│       ├── 03_intake.py       # Text intake form
│       ├── 04_track.py        # Case tracker
│       ├── 05_eval.py         # Eval results + run button
│       └── 06_voice.py        # Voice intake (Whisper + Groq extraction)
├── eval/                      # Regression harness
│   ├── harness.py             # Test runner
│   ├── scenarios.py           # 25 scenario definitions
│   └── assertions.py          # Assertion helpers
├── scripts/
│   ├── init_db.py             # Create tables (idempotent, safe to re-run)
│   ├── run_case.py            # CLI for submitting and managing cases
│   └── demo_crash.py          # Crash-recovery demonstration
├── .env.example               # Environment variable template
├── docker-compose.yml         # Postgres + Redis services
├── requirements.txt
└── .github/
    └── workflows/
        └── ci.yml             # Runs 25 eval scenarios on every push
```

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | Yes (live mode) | — | Get free at console.groq.com |
| `DATABASE_URL` | No | `postgresql://caseflow:caseflow@localhost:5432/caseflow` | Postgres connection string |
| `REDIS_URL` | No | `redis://localhost:6379/0` | Redis for Celery |
| `GROQ_MOCK` | No | `false` | `true` skips all LLM calls — for CI and local testing |

---

## Tech Stack

| Component | Technology |
|---|---|
| Agent framework | LangGraph 1.2.5 |
| LLM | Groq API — `llama-3.3-70b-versatile` |
| Speech-to-text | openai-whisper (local, base model) |
| State store | Postgres 15 with custom checkpointer |
| Background jobs | Celery 5 + Redis 7 |
| Dashboard | Streamlit |
| CI | GitHub Actions |
