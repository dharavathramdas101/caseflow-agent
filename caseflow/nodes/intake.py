"""Intake node — LLM extracts case details from raw intake text."""
import json
from typing import Any

from caseflow import llm


_SYSTEM = (
    "You are a legal intake specialist. Extract structured information from the "
    "intake form text provided. Reply ONLY with valid JSON, no markdown."
)

_PROMPT_TMPL_FULL = """Extract the following fields from this intake form text:
- client_name (full name of the injured party)
- incident_description (brief description of what happened, 1-2 sentences)

Return JSON: {{"client_name": "...", "incident_description": "..."}}

Intake text:
{text}"""

_PROMPT_TMPL_DESC_ONLY = """Extract a brief incident description (1-2 sentences) from this intake form text.

Return JSON: {{"incident_description": "..."}}

Intake text:
{text}"""


def intake_node(state: dict[str, Any]) -> dict[str, Any]:
    intake_text = state.get("intake_text", "")
    simulated_day = state.get("simulated_day", 0)
    pre_set_name = (state.get("client_name") or "").strip()

    if pre_set_name:
        # Name already provided by form — only extract description
        prompt = _PROMPT_TMPL_DESC_ONLY.format(text=intake_text)
        raw = llm.call(prompt, system_prompt=_SYSTEM, temperature=0)
        try:
            extracted = json.loads(raw)
        except json.JSONDecodeError:
            import re
            m = re.search(r"\{.*?\}", raw, re.DOTALL)
            extracted = json.loads(m.group()) if m else {}
        client_name = pre_set_name
        incident_description = extracted.get("incident_description", intake_text[:200])
    else:
        prompt = _PROMPT_TMPL_FULL.format(text=intake_text)
        raw = llm.call(prompt, system_prompt=_SYSTEM, temperature=0)
        try:
            extracted = json.loads(raw)
        except json.JSONDecodeError:
            import re
            m = re.search(r"\{.*?\}", raw, re.DOTALL)
            extracted = json.loads(m.group()) if m else {}
        client_name = extracted.get("client_name", "Unknown")
        incident_description = extracted.get("incident_description", intake_text[:200])

    doc_deadline = simulated_day + 14

    history_entry = {
        "day": simulated_day,
        "stage": "intake",
        "note": f"Intake completed for {client_name}. Doc deadline: day {doc_deadline}.",
    }

    updates = {
        "client_name": client_name,
        "incident_description": incident_description,
        "current_stage": "doc_collection",
        "doc_deadline_day": doc_deadline,
        "status_history": state.get("status_history", []) + [history_entry],
    }

    # Write to cases table so the dashboard can track this case
    try:
        from caseflow.db import upsert_case, get_engine
        import os
        upsert_case({**state, **updates})
    except Exception:
        pass

    return updates
