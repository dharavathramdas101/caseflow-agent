"""Document collection node — waits for docs, sends reminder, escalates on timeout."""
from typing import Any

from caseflow.clock import SimulatedClock


REMINDER_THRESHOLD_DAYS = 7   # send reminder if no docs by day 7 since intake
DOC_WAIT_STEP_DAYS = 1        # clock advance per waiting loop iteration


def document_collection_node(state: dict[str, Any]) -> dict[str, Any]:
    docs = state.get("documents_received", [])
    simulated_day: int = state.get("simulated_day", 0)
    doc_deadline: int = state.get("doc_deadline_day", simulated_day + 14)
    intake_date: int = state.get("intake_date_day", 0)
    reminder_sent: bool = state.get("reminder_sent", False)
    history: list = list(state.get("status_history", []))

    # Docs received — proceed
    if docs:
        history.append({
            "day": simulated_day,
            "stage": "doc_collection",
            "note": f"Documents received: {docs}. Proceeding to verification.",
        })
        return {
            "current_stage": "verification",
            "status_history": history,
        }

    # Deadline passed with no docs — escalate
    if simulated_day >= doc_deadline:
        reason = f"Document deadline (day {doc_deadline}) passed with no documents submitted."
        history.append({
            "day": simulated_day,
            "stage": "doc_collection",
            "note": reason,
        })
        return {
            "current_stage": "escalated",
            "escalation_reason": reason,
            "status_history": history,
        }

    # Send reminder if 7+ days since intake and not yet sent
    updates: dict[str, Any] = {}
    if not reminder_sent and (simulated_day - intake_date) >= REMINDER_THRESHOLD_DAYS:
        _fire_reminder(state["case_id"])
        updates["reminder_sent"] = True
        updates["reminder_sent_day"] = simulated_day
        history.append({
            "day": simulated_day,
            "stage": "doc_collection",
            "note": "Reminder sent to client for outstanding documents.",
        })

    # Advance clock and stay in doc_collection
    new_day = simulated_day + DOC_WAIT_STEP_DAYS
    history.append({
        "day": new_day,
        "stage": "doc_collection",
        "note": f"Waiting for documents. Clock advanced to day {new_day}.",
    })
    return {
        "simulated_day": new_day,
        "status_history": history,
        **updates,
    }


def _fire_reminder(case_id: str) -> None:
    """Dispatch Celery reminder task (best-effort; doesn't block agent)."""
    try:
        from worker.tasks import reminder_task
        reminder_task.delay(case_id)
    except Exception:
        # Worker not running in test/mock environments — safe to ignore
        pass
