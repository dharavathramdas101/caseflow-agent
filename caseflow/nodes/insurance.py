"""Insurance coordination node — drafts demand letter, waits for insurer response."""
from typing import Any

from caseflow import llm


INSURER_RESPONSE_DEADLINE_DAYS = 30
INSURANCE_WAIT_STEP_DAYS = 1

_SYSTEM = (
    "You are a personal injury attorney drafting settlement demand letters. "
    "Write professional, concise demand letters."
)

_DEMAND_TMPL = """Draft a settlement demand letter for this personal injury case.

Client: {client_name}
Case description: {description}
Documents on file: {docs}

The letter should:
1. State the facts of the incident
2. Describe injuries and damages
3. Demand a specific settlement amount (estimate based on case facts)
4. Set a 30-day response deadline

Write the complete letter text only, no JSON."""


def insurance_node(state: dict[str, Any]) -> dict[str, Any]:
    simulated_day: int = state.get("simulated_day", 0)
    demand_letter = state.get("demand_letter")
    demand_sent_day = state.get("demand_sent_day")
    insurer_responded: bool = state.get("insurer_responded", False)
    insurer_deadline: int | None = state.get("insurer_deadline_day")
    history: list = list(state.get("status_history", []))

    # If no demand letter yet, draft and "send" one
    if demand_letter is None:
        prompt = _DEMAND_TMPL.format(
            client_name=state.get("client_name", "Client"),
            description=state.get("incident_description", ""),
            docs=", ".join(state.get("documents_received", [])),
        )
        demand_letter = llm.call(prompt, system_prompt=_SYSTEM, temperature=0.2)
        demand_sent_day = simulated_day
        insurer_deadline = simulated_day + INSURER_RESPONSE_DEADLINE_DAYS

        history.append({
            "day": simulated_day,
            "stage": "insurance",
            "note": f"Demand letter drafted and sent. Insurer deadline: day {insurer_deadline}.",
        })

        return {
            "demand_letter": demand_letter,
            "demand_sent_day": demand_sent_day,
            "insurer_deadline_day": insurer_deadline,
            "current_stage": "insurance",
            "status_history": history,
        }

    # Insurer responded — close case
    if insurer_responded:
        history.append({
            "day": simulated_day,
            "stage": "insurance",
            "note": f"Insurer responded: {state.get('insurer_response', 'response received')}. Case closing.",
        })
        return {
            "current_stage": "closed",
            "status_history": history,
        }

    # Deadline passed with no response — escalate
    if insurer_deadline is not None and simulated_day >= insurer_deadline:
        reason = f"Insurer failed to respond by day {insurer_deadline} (day {simulated_day})."
        history.append({
            "day": simulated_day,
            "stage": "insurance",
            "note": reason,
        })
        return {
            "current_stage": "escalated",
            "escalation_reason": reason,
            "status_history": history,
        }

    # Still waiting — advance clock
    new_day = simulated_day + INSURANCE_WAIT_STEP_DAYS
    history.append({
        "day": new_day,
        "stage": "insurance",
        "note": f"Waiting for insurer response. Clock advanced to day {new_day}.",
    })
    return {
        "simulated_day": new_day,
        "current_stage": "insurance",
        "status_history": history,
    }
