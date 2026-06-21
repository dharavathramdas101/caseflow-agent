"""CLI to start or resume a CaseFlow case.

Usage:
  # Start a new case
  python scripts/run_case.py --case-id CASE-001 --intake "Client was injured in a car accident..."

  # Resume an existing case (after crash or manual pause)
  python scripts/run_case.py --case-id CASE-001 --resume

  # Inject documents and continue
  python scripts/run_case.py --case-id CASE-001 --add-docs "medical_records.pdf,police_report.pdf"

  # Mark insurer as responded and continue
  python scripts/run_case.py --case-id CASE-001 --insurer-response "Settlement offer of $50,000 accepted."

  # Status check (reads from persisted state, no LLM)
  python scripts/run_case.py --case-id CASE-001 --status
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

from caseflow.db import get_engine, create_all_tables
from caseflow.graph import build_graph_with_postgres
from caseflow.schema import initial_state
from caseflow.checkpointer import PostgresCheckpointer


DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://caseflow:caseflow@localhost:5432/caseflow"
)


def get_checkpointer() -> PostgresCheckpointer:
    return PostgresCheckpointer(DATABASE_URL)


def get_current_state(case_id: str) -> dict | None:
    cp = get_checkpointer()
    config = {"configurable": {"thread_id": case_id}}
    tup = cp.get_tuple(config)
    if tup is None:
        return None
    return tup.checkpoint.get("channel_values", {})


def run(args):
    engine = get_engine(DATABASE_URL)
    create_all_tables(engine)

    graph = build_graph_with_postgres(DATABASE_URL)
    config = {"configurable": {"thread_id": args.case_id}}

    if args.status:
        state = get_current_state(args.case_id)
        if state is None:
            print(f"No state found for case {args.case_id}")
            return
        print(f"\n=== Case {args.case_id} Status ===")
        print(f"Stage:         {state.get('current_stage', 'unknown')}")
        print(f"Client:        {state.get('client_name', 'unknown')}")
        print(f"Simulated day: {state.get('simulated_day', 0)}")
        print(f"Docs received: {state.get('documents_received', [])}")
        print(f"Verification:  {state.get('verification_result', 'N/A')}")
        print(f"Demand sent:   {'yes (day ' + str(state.get('demand_sent_day')) + ')' if state.get('demand_sent_day') else 'no'}")
        print(f"Insurer resp:  {state.get('insurer_responded', False)}")
        print(f"Escalated:     {state.get('current_stage') == 'escalated'}")
        if state.get("escalation_reason"):
            print(f"Esc reason:    {state.get('escalation_reason')}")
        return

    if args.add_docs:
        docs = [d.strip() for d in args.add_docs.split(",")]
        current = get_current_state(args.case_id) or {}
        existing = current.get("documents_received", [])
        update = {"documents_received": existing + docs}
        print(f"Injecting docs {docs} into case {args.case_id}, then resuming...")
        result = graph.invoke(update, config=config)
        print(f"Stage after doc injection: {result.get('current_stage')}")
        return

    if args.insurer_response:
        update = {
            "insurer_responded": True,
            "insurer_response": args.insurer_response,
        }
        print(f"Marking insurer response for case {args.case_id}, then resuming...")
        result = graph.invoke(update, config=config)
        print(f"Stage after insurer response: {result.get('current_stage')}")
        return

    if args.resume:
        current = get_current_state(args.case_id)
        if current is None:
            print(f"No checkpoint found for {args.case_id}. Use --intake to start.")
            return
        print(f"Resuming case {args.case_id} from stage: {current.get('current_stage')}")
        result = graph.invoke(None, config=config)
        print(f"Final stage: {result.get('current_stage')}")
        return

    # Start a new case
    if not args.intake:
        print("Error: --intake text required to start a new case.")
        sys.exit(1)

    state = initial_state(
        case_id=args.case_id,
        intake_text=args.intake,
        simulated_day=0,
    )
    print(f"Starting case {args.case_id}...")
    result = graph.invoke(state, config=config)
    print(f"Case {args.case_id} reached stage: {result.get('current_stage')}")
    print(f"Client: {result.get('client_name')}")
    print(f"Simulated day: {result.get('simulated_day')}")


def main():
    parser = argparse.ArgumentParser(description="CaseFlow case runner")
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--intake", help="Raw intake text to start a new case")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--add-docs", help="Comma-separated doc names to inject")
    parser.add_argument("--insurer-response", help="Mark insurer as responded with this text")
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
