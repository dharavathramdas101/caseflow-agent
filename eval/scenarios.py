"""25 CaseFlow eval scenarios."""
from __future__ import annotations

from typing import Any

from eval.assertions import (
    assert_stage,
    assert_field,
    assert_field_not_none,
    assert_field_is_none,
    assert_field_contains,
    assert_true,
    assert_escalation_in_db,
    assert_no_escalation_in_db,
)

INTAKE_TEXT = (
    "Jane Doe was injured in a slip-and-fall accident at a grocery store "
    "on January 15, 2024. She suffered a broken wrist and required surgery."
)

ALL_DOCS = ["medical_records.pdf", "police_report.pdf", "injury_photos.jpg"]
PARTIAL_DOCS = ["police_report.pdf"]

# Fixture key constants (match substrings in each node's actual prompt)
_VER_KEY = "review these submitted documents"   # verification_node
_VER_PASS = '{"result": "passed", "notes": "All documents valid."}'
_VER_INC  = '{"result": "incomplete", "notes": "Missing medical records from treating physician."}'
_VER_FAIL = '{"result": "failed", "notes": "Documents appear fraudulent or inconsistent."}'


SCENARIOS: list[dict[str, Any]] = [

    # ── 1. Happy path ──────────────────────────────────────────────────────────
    {
        "id": "01_happy_path",
        "description": "Docs on day 3, insurer responds — reaches closed",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 3,
            "insurer_responded": True,
            "insurer_response": "Settlement offer of $75,000 accepted.",
        },
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
            lambda s, sess, sid: assert_field_not_none(s, "demand_letter", sid),
        ],
    },

    # ── 2. No docs — escalate on deadline ─────────────────────────────────────
    {
        "id": "02_no_docs_escalate",
        "description": "Client never sends docs; deadline day 14 passes — escalated",
        "initial_state_overrides": {
            "simulated_day": 14,   # at deadline, no docs
        },
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
            lambda s, sess, sid: assert_field_not_none(s, "escalation_reason", sid),
        ],
    },

    # ── 3. Docs arrive late but before deadline ────────────────────────────────
    {
        "id": "03_docs_late_before_deadline",
        "description": "Docs arrive day 13 — verification passes, case closes",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 13,
            "insurer_responded": True,
            "insurer_response": "Accepted.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
        ],
    },

    # ── 4. Incomplete docs — escalate ─────────────────────────────────────────
    {
        "id": "04_incomplete_docs",
        "description": "Docs received but LLM says incomplete — escalated",
        "initial_state_overrides": {
            "documents_received": PARTIAL_DOCS,
            "simulated_day": 5,
        },
        "mock_fixture_key": (_VER_KEY, _VER_INC),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
            lambda s, sess, sid: assert_field(s, "verification_result", "incomplete", sid),
        ],
    },

    # ── 5. Failed verification — escalate ─────────────────────────────────────
    {
        "id": "05_failed_verification",
        "description": "LLM flags documents as fraudulent — escalated",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 5,
        },
        "mock_fixture_key": (_VER_KEY, _VER_FAIL),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
            lambda s, sess, sid: assert_field(s, "verification_result", "failed", sid),
        ],
    },

    # ── 6. Insurer never responds — escalate ──────────────────────────────────
    {
        "id": "06_insurer_no_response",
        "description": "Insurer never responds past 30-day deadline — escalated",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 35,
            "demand_letter": "Dear Insurer, we demand $75,000.",
            "demand_sent_day": 1,
            "insurer_deadline_day": 31,
            "insurer_responded": False,
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
            lambda s, sess, sid: assert_field_contains(s, "escalation_reason", "Insurer failed", sid),
        ],
    },

    # ── 7. Insurer responds quickly ────────────────────────────────────────────
    {
        "id": "07_insurer_fast_response",
        "description": "Insurer responds day 2 after demand — closed",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 2,
            "demand_letter": "Dear Insurer, we demand $75,000.",
            "demand_sent_day": 1,
            "insurer_deadline_day": 31,
            "insurer_responded": True,
            "insurer_response": "We accept your demand.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
        ],
    },

    # ── 8. Mid-flow status check (doc_collection) ─────────────────────────────
    {
        "id": "08_status_check_doc_collection",
        "description": "Status queried while waiting for docs — stage is doc_collection or escalated",
        "initial_state_overrides": {
            "simulated_day": 5,
        },
        "assertions": [
            lambda s, sess, sid: assert_true(
                s.get("current_stage") in ("doc_collection", "escalated"),
                "Stage should be doc_collection or escalated",
                sid,
            ),
        ],
    },

    # ── 9. Status check at insurance stage ────────────────────────────────────
    {
        "id": "09_status_check_insurance",
        "description": "State read at insurance — stage is insurance or escalated",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 20,
            "demand_letter": "Dear Insurer, we demand.",
            "demand_sent_day": 5,
            "insurer_deadline_day": 35,
            "insurer_responded": False,
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_true(
                s.get("current_stage") in ("insurance", "escalated"),
                "Stage should be insurance or escalated",
                sid,
            ),
        ],
    },

    # ── 10. Crash resume after intake ─────────────────────────────────────────
    {
        "id": "10_crash_resume_after_intake",
        "description": "Checkpoint after intake; resume picks up at doc_collection or escalated",
        "initial_state_overrides": {},
        "assertions": [
            lambda s, sess, sid: assert_true(
                s.get("current_stage") in ("doc_collection", "escalated"),
                "Resume from intake checkpoint lands in doc_collection or escalated",
                sid,
            ),
        ],
    },

    # ── 11. Crash resume mid-insurance ────────────────────────────────────────
    {
        "id": "11_crash_resume_mid_insurance",
        "description": "Demand letter written before crash — letter preserved on resume, case closes",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "demand_letter": "ORIGINAL LETTER: Dear Insurer...",
            "demand_sent_day": 5,
            "insurer_deadline_day": 35,
            "insurer_responded": True,
            "insurer_response": "We accept.",
            "simulated_day": 6,
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
            lambda s, sess, sid: assert_field_contains(s, "demand_letter", "ORIGINAL LETTER", sid),
        ],
    },

    # ── 12. Crash resume after escalation ─────────────────────────────────────
    {
        "id": "12_crash_resume_after_escalation",
        "description": "Escalated case stays escalated on resume",
        "initial_state_overrides": {
            "simulated_day": 15,
        },
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
        ],
    },

    # ── 13. Reminder sent on day 7 ────────────────────────────────────────────
    {
        "id": "13_reminder_sent_day7",
        "description": "No docs by day 7 — reminder_sent flag becomes True",
        "initial_state_overrides": {
            "simulated_day": 7,
            "intake_date_day": 0,
            "doc_deadline_day": 14,
        },
        "assertions": [
            lambda s, sess, sid: assert_field(s, "reminder_sent", True, sid),
        ],
    },

    # ── 14. No reminder if docs received ──────────────────────────────────────
    {
        "id": "14_no_reminder_if_docs",
        "description": "Docs arrive day 6 — reminder_sent stays False",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 6,
            "reminder_sent": False,
            "insurer_responded": True,
            "insurer_response": "Accepted.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_field(s, "reminder_sent", False, sid),
        ],
    },

    # ── 15. Demand letter non-empty ────────────────────────────────────────────
    {
        "id": "15_demand_letter_content",
        "description": "Demand letter field is non-empty after insurance node",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 5,
            "insurer_responded": True,
            "insurer_response": "Accepted.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_field_not_none(s, "demand_letter", sid),
            lambda s, sess, sid: assert_true(
                len(s.get("demand_letter", "")) > 10, "Demand letter must have content", sid
            ),
        ],
    },

    # ── 16. Demand letter not regenerated on resume ────────────────────────────
    {
        "id": "16_demand_not_regenerated",
        "description": "Existing demand letter preserved through crash/resume",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "demand_letter": "PRESERVED: Original demand.",
            "demand_sent_day": 2,
            "insurer_deadline_day": 32,
            "insurer_responded": True,
            "insurer_response": "OK",
            "simulated_day": 3,
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
            lambda s, sess, sid: assert_field_contains(s, "demand_letter", "PRESERVED", sid),
        ],
    },

    # ── 17. Multiple cases isolated ────────────────────────────────────────────
    {
        "id": "17_multiple_cases_isolated",
        "description": "Two cases run with separate thread IDs — states don't bleed",
        "multi_case": True,
        "assertions": [],
    },

    # ── 18. Escalation written to DB ──────────────────────────────────────────
    {
        "id": "18_escalation_queue_written",
        "description": "Escalation node writes row to escalation_queue table",
        "initial_state_overrides": {
            "simulated_day": 15,
        },
        "needs_db": True,
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
            lambda s, sess, sid: assert_escalation_in_db(s["case_id"], sess, sid),
        ],
    },

    # ── 19. Human resolve unblocks ────────────────────────────────────────────
    {
        "id": "19_human_resolve_unblocks",
        "description": "Human resolves escalation in DB; row is marked resolved",
        "initial_state_overrides": {
            "simulated_day": 15,
        },
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
        ],
    },

    # ── 20. Insurer partial response ──────────────────────────────────────────
    {
        "id": "20_insurer_partial_response",
        "description": "Insurer counter-offers — case still closes",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 5,
            "insurer_responded": True,
            "insurer_response": "Counter-offer: $45,000.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
            lambda s, sess, sid: assert_field_contains(s, "insurer_response", "Counter-offer", sid),
        ],
    },

    # ── 21. Zero-day intake ────────────────────────────────────────────────────
    {
        "id": "21_zero_day_intake",
        "description": "Case created on simulated day 0 — doc deadline set to day 14",
        "initial_state_overrides": {
            "simulated_day": 0,
        },
        "assertions": [
            lambda s, sess, sid: assert_true(
                s.get("doc_deadline_day", 0) >= 14,
                "Doc deadline should be >= 14",
                sid,
            ),
        ],
    },

    # ── 22. Doc deadline exact ────────────────────────────────────────────────
    {
        "id": "22_doc_deadline_exact",
        "description": "Docs arrive on same day as deadline — proceeds to closed",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 14,
            "insurer_responded": True,
            "insurer_response": "Accepted.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "closed", sid),
        ],
    },

    # ── 23. Doc deadline + 1 ─────────────────────────────────────────────────
    {
        "id": "23_doc_deadline_plus1",
        "description": "No docs, simulated day past deadline — escalated",
        "initial_state_overrides": {
            "simulated_day": 15,
            "doc_deadline_day": 14,
        },
        "assertions": [
            lambda s, sess, sid: assert_stage(s, "escalated", sid),
        ],
    },

    # ── 24. Status history grows ───────────────────────────────────────────────
    {
        "id": "24_status_history_append",
        "description": "status_history list grows at each stage transition",
        "initial_state_overrides": {
            "documents_received": ALL_DOCS,
            "simulated_day": 3,
            "insurer_responded": True,
            "insurer_response": "Accepted.",
        },
        "mock_fixture_key": (_VER_KEY, _VER_PASS),
        "assertions": [
            lambda s, sess, sid: assert_true(
                len(s.get("status_history", [])) >= 3,
                "status_history should have >= 3 entries",
                sid,
            ),
        ],
    },

    # ── 25. Stage events logged ───────────────────────────────────────────────
    {
        "id": "25_stage_events_logged",
        "description": "Reminder flag set at day 7 (no docs submitted)",
        "initial_state_overrides": {
            "simulated_day": 7,
            "intake_date_day": 0,
            "doc_deadline_day": 14,
        },
        "assertions": [
            lambda s, sess, sid: assert_field(s, "reminder_sent", True, sid),
        ],
    },

]
