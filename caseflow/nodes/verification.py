"""Verification node — LLM checks document completeness."""
import json
import re
from typing import Any

from caseflow import llm


_SYSTEM = (
    "You are a legal document reviewer for personal injury cases. "
    "Evaluate whether the submitted documents are sufficient. "
    "Reply ONLY with valid JSON, no markdown."
)

_PROMPT_TMPL = """Review these submitted documents for a personal injury case:

Documents submitted: {docs}
Case description: {description}

Required documents checklist:
- Medical records from treating physician
- Incident/police report or photographs
- Proof of lost wages (if claimed)

Respond with JSON:
{{"result": "passed"|"incomplete"|"failed", "notes": "brief explanation"}}

Use "passed" if core documents are present.
Use "incomplete" if important but non-critical documents are missing.
Use "failed" if documents are fraudulent, contradictory, or clearly insufficient."""


def verification_node(state: dict[str, Any]) -> dict[str, Any]:
    docs = state.get("documents_received", [])
    description = state.get("incident_description", "")
    simulated_day: int = state.get("simulated_day", 0)
    history: list = list(state.get("status_history", []))

    prompt = _PROMPT_TMPL.format(
        docs=", ".join(docs) if docs else "none",
        description=description,
    )
    raw = llm.call(prompt, system_prompt=_SYSTEM, temperature=0)

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*?\}", raw, re.DOTALL)
        result = json.loads(m.group()) if m else {"result": "incomplete", "notes": raw}

    vr = result.get("result", "incomplete")
    notes = result.get("notes", "")

    if vr not in ("passed", "incomplete", "failed"):
        vr = "incomplete"

    history.append({
        "day": simulated_day,
        "stage": "verification",
        "note": f"Verification result: {vr}. {notes}",
    })

    next_stage = "insurance" if vr == "passed" else "escalated"
    escalation_reason = None
    if vr != "passed":
        escalation_reason = f"Document verification {vr}: {notes}"

    return {
        "current_stage": next_stage,
        "verification_result": vr,
        "verification_notes": notes,
        "escalation_reason": escalation_reason,
        "status_history": history,
    }
