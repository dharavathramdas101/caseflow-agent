"""Escalation node — writes to DB queue and suspends the workflow."""
import os
from datetime import datetime, timezone
from typing import Any


def escalation_node(state: dict[str, Any]) -> dict[str, Any]:
    case_id = state.get("case_id", "unknown")
    reason = state.get("escalation_reason", "Manual escalation")
    stage_at_esc = state.get("current_stage", "unknown")
    simulated_day: int = state.get("simulated_day", 0)
    history: list = list(state.get("status_history", []))

    _write_to_queue(case_id, reason, stage_at_esc, simulated_day)

    history.append({
        "day": simulated_day,
        "stage": "escalated",
        "note": f"Case escalated to human review. Reason: {reason}",
    })

    return {
        "current_stage": "escalated",
        "status_history": history,
    }


def _write_to_queue(
    case_id: str,
    reason: str,
    stage_at_esc: str,
    simulated_day: int,
) -> None:
    """Write escalation record to DB (best-effort; silently skipped if DB unavailable)."""
    try:
        from sqlalchemy import create_engine, text
        db_url = os.environ.get(
            "DATABASE_URL",
            "postgresql://caseflow:caseflow@localhost:5432/caseflow",
        )
        engine = create_engine(db_url, pool_pre_ping=True, connect_args=(
            {"connect_timeout": 3} if "postgresql" in db_url else {}
        ))
        with engine.connect() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO escalation_queue
                      (case_id, reason, stage_at_esc, simulated_day, created_at)
                    VALUES
                      (:cid, :reason, :stage, :day, :now)
                    """
                ),
                {
                    "cid": case_id,
                    "reason": reason,
                    "stage": stage_at_esc,
                    "day": simulated_day,
                    "now": datetime.now(timezone.utc).isoformat(),
                },
            )
            conn.commit()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("escalation DB write skipped: %s", exc)
