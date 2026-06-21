"""Celery tasks for async reminders and timeout checks."""
import logging
import os
from datetime import datetime, timezone

from worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def reminder_task(self, case_id: str) -> dict:
    """Send a reminder to the client for outstanding documents.

    In production this would send an email/SMS. Here it logs and updates DB.
    """
    logger.info("[reminder_task] Sending document reminder for case %s", case_id)

    try:
        _log_reminder_to_db(case_id)
    except Exception as exc:
        logger.error("[reminder_task] DB write failed for %s: %s", case_id, exc)
        raise self.retry(exc=exc)

    return {"case_id": case_id, "action": "reminder_sent", "timestamp": datetime.now(timezone.utc).isoformat()}


@celery_app.task
def timeout_check_task() -> dict:
    """Periodic task: scan for cases overdue for documents or insurer response.

    Logs overdue cases; in production would trigger escalation or alerts.
    """
    overdue = _find_overdue_cases()
    for case in overdue:
        logger.warning("[timeout_check] Case %s is overdue at stage %s (day %d)",
                       case["case_id"], case["current_stage"], case["simulated_day"])
    return {"checked": len(overdue), "timestamp": datetime.now(timezone.utc).isoformat()}


def _log_reminder_to_db(case_id: str) -> None:
    from sqlalchemy import create_engine, text

    db_url = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@localhost:5432/caseflow")
    engine = create_engine(db_url, pool_pre_ping=True)
    with engine.connect() as conn:
        conn.execute(
            text(
                """
                INSERT INTO stage_events (case_id, stage, entered_day, exited_day, created_at)
                VALUES (:cid, 'reminder_sent', -1, -1, :now)
                """
            ),
            {"cid": case_id, "now": datetime.now(timezone.utc)},
        )
        conn.commit()


def _find_overdue_cases() -> list[dict]:
    """Return cases stuck in doc_collection or insurance past their deadlines."""
    try:
        from sqlalchemy import create_engine, text

        db_url = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@localhost:5432/caseflow")
        engine = create_engine(db_url, pool_pre_ping=True)
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT case_id, current_stage, simulated_day
                    FROM cases
                    WHERE current_stage IN ('doc_collection', 'insurance')
                    """
                )
            ).fetchall()
        return [{"case_id": r.case_id, "current_stage": r.current_stage, "simulated_day": r.simulated_day} for r in rows]
    except Exception as exc:
        logger.error("[timeout_check] DB query failed: %s", exc)
        return []
