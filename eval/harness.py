"""CaseFlow eval / regression harness.

Run:  GROQ_MOCK=true python -m eval.harness
Env:  DATABASE_URL  (default: postgres://caseflow:caseflow@localhost:5432/caseflow)
      GROQ_MOCK=true  (skip real LLM calls)
"""
from __future__ import annotations

import os
import sys
import traceback
import uuid
from typing import Any

# Ensure project root on path when run as __main__
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

# Force mock mode for eval unless explicitly overridden
if "GROQ_MOCK" not in os.environ:
    os.environ["GROQ_MOCK"] = "true"

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from caseflow.db import Base, create_all_tables, drop_all_tables
from caseflow.graph import build_graph
from caseflow.schema import initial_state
from caseflow import llm as llm_module
from eval.scenarios import SCENARIOS, INTAKE_TEXT
from eval.assertions import AssertionError_

_PG_DEFAULT = "postgresql://caseflow:caseflow@localhost:5432/caseflow"
DATABASE_URL = os.environ.get("DATABASE_URL", _PG_DEFAULT)


def _probe_db(url: str) -> bool:
    """Return True if the DB is reachable."""
    try:
        from sqlalchemy import create_engine, text
        eng = create_engine(url, connect_args={"connect_timeout": 3}, pool_pre_ping=True)
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
        eng.dispose()
        return True
    except Exception:
        return False


def _effective_db_url() -> str:
    """Use configured Postgres if reachable, else fall back to SQLite."""
    if _probe_db(DATABASE_URL):
        return DATABASE_URL
    sqlite_path = os.path.join(os.path.dirname(__file__), "..", "eval_test.db")
    sqlite_url = f"sqlite:///{os.path.abspath(sqlite_path)}"
    print(f"  [harness] Postgres unreachable — using SQLite fallback: {sqlite_url}")
    return sqlite_url


PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"
SKIP = "\033[93mSKIP\033[0m"


class TestRunner:
    def __init__(self, database_url: str | None = None):
        self.database_url = database_url or _effective_db_url()
        # Expose effective URL to all submodules (escalation_node, etc.)
        os.environ["DATABASE_URL"] = self.database_url
        self._results: list[dict] = []

    def run_all(self) -> int:
        """Run all scenarios. Returns exit code (0=all pass, 1=any fail)."""
        print(f"\n{'='*60}")
        print("CaseFlow Eval Harness")
        print(f"  DB: {self.database_url}")
        print(f"{'='*60}\n")

        # Ensure all tables exist once before running scenarios
        _boot_engine = create_engine(self.database_url, pool_pre_ping=True)
        create_all_tables(_boot_engine)
        _boot_engine.dispose()

        for scenario in SCENARIOS:
            self._run_one(scenario)

        return self._report()

    def _run_one(self, scenario: dict) -> None:
        sid = scenario["id"]
        desc = scenario["description"]

        if scenario.get("multi_case"):
            self._run_multi_case(scenario)
            return

        # Register any scenario-specific LLM fixture
        fixture = scenario.get("mock_fixture_key")
        if fixture:
            llm_module.register_mock_fixture(fixture[0], fixture[1])

        case_id = f"EVAL-{sid}-{uuid.uuid4().hex[:6]}"
        engine = create_engine(self.database_url, pool_pre_ping=True)
        Session = sessionmaker(bind=engine, expire_on_commit=False)

        try:
            graph = build_graph(checkpointer=None)  # in-memory for eval speed
            config = {"configurable": {"thread_id": case_id}}

            overrides = scenario.get("initial_state_overrides", {})
            state = initial_state(case_id=case_id, intake_text=INTAKE_TEXT)
            state.update(overrides)

            # Apply pre-invoke hook (modifies state in-place)
            hook = scenario.get("pre_invoke_hook")
            if hook:
                hook(graph, config, state)

            result = graph.invoke(state, config=config)

            # Run assertions
            with Session() as session:
                for assertion in scenario.get("assertions", []):
                    assertion(result, session, sid)

            self._results.append({"id": sid, "status": "pass", "desc": desc})
            print(f"  {PASS}  {sid}: {desc}")

        except AssertionError_ as exc:
            self._results.append({"id": sid, "status": "fail", "desc": desc, "error": str(exc)})
            print(f"  {FAIL}  {sid}: {desc}")
            print(f"         → {exc}")

        except Exception as exc:
            self._results.append({"id": sid, "status": "fail", "desc": desc, "error": str(exc)})
            print(f"  {FAIL}  {sid}: {desc}")
            print(f"         → {type(exc).__name__}: {exc}")
            if os.environ.get("EVAL_TRACEBACK"):
                traceback.print_exc()

        finally:
            engine.dispose()

    def _run_multi_case(self, scenario: dict) -> None:
        """Scenario 17: two cases run in isolation."""
        sid = scenario["id"]
        desc = scenario["description"]
        try:
            from caseflow import llm as llm_module
            llm_module.register_mock_fixture(
                "verify documents",
                '{"result": "passed", "notes": "All good."}'
            )

            engine = create_engine(self.database_url, pool_pre_ping=True)
            graph = build_graph(checkpointer=None)

            case_a = f"EVAL-multi-A-{uuid.uuid4().hex[:4]}"
            case_b = f"EVAL-multi-B-{uuid.uuid4().hex[:4]}"

            state_a = initial_state(case_id=case_a, intake_text=INTAKE_TEXT)
            state_a.update({
                "documents_received": ["medical.pdf"],
                "simulated_day": 3,
                "insurer_responded": True,
                "insurer_response": "A accepted.",
            })

            state_b = initial_state(case_id=case_b, intake_text=INTAKE_TEXT)
            state_b.update({"simulated_day": 15})  # no docs → escalate

            result_a = graph.invoke(state_a, config={"configurable": {"thread_id": case_a}})
            result_b = graph.invoke(state_b, config={"configurable": {"thread_id": case_b}})

            assert result_a.get("case_id") == case_a, "Case A ID mismatch"
            assert result_b.get("case_id") == case_b, "Case B ID mismatch"
            assert result_b.get("current_stage") == "escalated", "Case B should be escalated"

            self._results.append({"id": sid, "status": "pass", "desc": desc})
            print(f"  {PASS}  {sid}: {desc}")
            engine.dispose()

        except Exception as exc:
            self._results.append({"id": sid, "status": "fail", "desc": desc, "error": str(exc)})
            print(f"  {FAIL}  {sid}: {desc}")
            print(f"         → {exc}")

    def _report(self) -> int:
        total = len(self._results)
        passed = sum(1 for r in self._results if r["status"] == "pass")
        failed = total - passed

        print(f"\n{'='*60}")
        print(f"Results: {passed}/{total} PASSED  |  {failed} FAILED")
        print(f"{'='*60}\n")

        if failed > 0:
            print("Failed scenarios:")
            for r in self._results:
                if r["status"] == "fail":
                    print(f"  ✗ {r['id']}: {r['desc']}")
                    print(f"    {r.get('error', '')}")
            return 1
        return 0


def main():
    runner = TestRunner()
    sys.exit(runner.run_all())


if __name__ == "__main__":
    main()
