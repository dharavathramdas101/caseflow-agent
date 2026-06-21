"""CaseState TypedDict — the single source of truth for all agent state."""
from __future__ import annotations

from typing import Annotated, Any, Optional
from typing_extensions import TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

STAGES = [
    "intake",
    "doc_collection",
    "verification",
    "insurance",
    "escalated",
    "closed",
]


class CaseState(TypedDict):
    # Identity
    case_id: str
    client_name: str
    incident_description: str
    intake_text: str                    # raw intake form text fed to LLM
    phone: str
    email: str
    incident_date: str                  # ISO date string "YYYY-MM-DD"

    # Clock
    intake_date_day: int                # simulated day of intake
    simulated_day: int                  # current simulated day

    # Workflow position
    current_stage: str                  # one of STAGES

    # Document collection
    documents_received: list[str]       # filenames / descriptions
    doc_deadline_day: int               # intake_date_day + 14
    reminder_sent: bool
    reminder_sent_day: Optional[int]

    # Verification
    verification_result: Optional[str]  # "passed" | "failed" | "incomplete"
    verification_notes: Optional[str]

    # Insurance coordination
    demand_letter: Optional[str]
    demand_sent_day: Optional[int]
    insurer_responded: bool
    insurer_response: Optional[str]
    insurer_deadline_day: Optional[int] # demand_sent_day + 30

    # Escalation
    escalation_reason: Optional[str]

    # Audit trail (append-only)
    status_history: list[dict[str, Any]]  # {"day": N, "stage": X, "note": Y}

    # LangGraph message bus (used only by LLM-calling nodes)
    messages: Annotated[list[BaseMessage], add_messages]


def initial_state(
    case_id: str,
    intake_text: str,
    client_name: str = "",
    phone: str = "",
    email: str = "",
    incident_date: str = "",
    simulated_day: int = 0,
) -> dict:
    """Return a blank CaseState-compatible dict for a new case."""
    return {
        "case_id": case_id,
        "client_name": client_name,
        "incident_description": "",
        "intake_text": intake_text,
        "phone": phone,
        "email": email,
        "incident_date": incident_date,
        "intake_date_day": simulated_day,
        "simulated_day": simulated_day,
        "current_stage": "intake",
        "documents_received": [],
        "doc_deadline_day": simulated_day + 14,
        "reminder_sent": False,
        "reminder_sent_day": None,
        "verification_result": None,
        "verification_notes": None,
        "demand_letter": None,
        "demand_sent_day": None,
        "insurer_responded": False,
        "insurer_response": None,
        "insurer_deadline_day": None,
        "escalation_reason": None,
        "status_history": [],
        "messages": [],
    }
