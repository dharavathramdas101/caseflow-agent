"""Assertion helpers for the CaseFlow eval harness."""
from __future__ import annotations

from typing import Any


class AssertionError_(Exception):
    """Eval-specific assertion error with context."""
    pass


def assert_stage(state: dict, expected: str, scenario: str = "") -> None:
    actual = state.get("current_stage")
    if actual != expected:
        raise AssertionError_(
            f"[{scenario}] Stage mismatch: expected={expected!r}, got={actual!r}"
        )


def assert_field(state: dict, key: str, expected: Any, scenario: str = "") -> None:
    actual = state.get(key)
    if actual != expected:
        raise AssertionError_(
            f"[{scenario}] Field {key!r}: expected={expected!r}, got={actual!r}"
        )


def assert_field_not_none(state: dict, key: str, scenario: str = "") -> None:
    if state.get(key) is None:
        raise AssertionError_(
            f"[{scenario}] Field {key!r} should not be None, got None"
        )


def assert_field_is_none(state: dict, key: str, scenario: str = "") -> None:
    if state.get(key) is not None:
        raise AssertionError_(
            f"[{scenario}] Field {key!r} should be None, got {state.get(key)!r}"
        )


def assert_field_contains(state: dict, key: str, substring: str, scenario: str = "") -> None:
    val = state.get(key) or ""
    if substring not in str(val):
        raise AssertionError_(
            f"[{scenario}] Field {key!r} should contain {substring!r}, got {val!r}"
        )


def assert_true(condition: bool, message: str, scenario: str = "") -> None:
    if not condition:
        raise AssertionError_(f"[{scenario}] {message}")


def assert_escalation_in_db(case_id: str, session, scenario: str = "") -> None:
    from sqlalchemy import text
    row = session.execute(
        text("SELECT id FROM escalation_queue WHERE case_id = :cid"),
        {"cid": case_id},
    ).fetchone()
    if row is None:
        raise AssertionError_(
            f"[{scenario}] No escalation row found for case_id={case_id!r}"
        )


def assert_no_escalation_in_db(case_id: str, session, scenario: str = "") -> None:
    from sqlalchemy import text
    row = session.execute(
        text("SELECT id FROM escalation_queue WHERE case_id = :cid"),
        {"cid": case_id},
    ).fetchone()
    if row is not None:
        raise AssertionError_(
            f"[{scenario}] Unexpected escalation row for case_id={case_id!r}"
        )


def assert_stage_event_count(case_id: str, session, min_count: int, scenario: str = "") -> None:
    from sqlalchemy import text
    count = session.execute(
        text("SELECT COUNT(*) FROM stage_events WHERE case_id = :cid"),
        {"cid": case_id},
    ).scalar()
    if (count or 0) < min_count:
        raise AssertionError_(
            f"[{scenario}] stage_events for {case_id!r}: expected >= {min_count}, got {count}"
        )
