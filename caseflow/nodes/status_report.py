"""Status report node — reads from persisted state only, no LLM call."""
from typing import Any


def status_report_node(state: dict[str, Any]) -> dict[str, Any]:
    """Build a status summary from state. Called at END for closed cases,
    or can be invoked mid-flow via the run_case CLI for a status snapshot."""
    simulated_day: int = state.get("simulated_day", 0)
    history: list = list(state.get("status_history", []))

    summary = {
        "case_id": state.get("case_id"),
        "client_name": state.get("client_name"),
        "current_stage": state.get("current_stage"),
        "simulated_day": simulated_day,
        "documents_received": state.get("documents_received", []),
        "verification_result": state.get("verification_result"),
        "demand_sent": state.get("demand_sent_day") is not None,
        "insurer_responded": state.get("insurer_responded", False),
        "escalated": state.get("current_stage") == "escalated",
        "escalation_reason": state.get("escalation_reason"),
        "history_entries": len(history),
    }

    history.append({
        "day": simulated_day,
        "stage": state.get("current_stage", "unknown"),
        "note": f"Status report generated: {summary}",
    })

    return {
        "status_history": history,
        "_status_report": summary,
    }
