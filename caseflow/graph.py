"""CaseFlow LangGraph state machine.

Topology:
  START → intake → doc_collection → verification → insurance → status_report → END
                        ↓ (deadline)          ↓ (fail)       ↓ (timeout)
                    escalation ──────────────────────────────────────────→ END
"""
import os
from typing import Any

from langgraph.graph import StateGraph, START, END

from caseflow.schema import CaseState
from caseflow.checkpointer import PostgresCheckpointer
from caseflow.nodes.intake import intake_node
from caseflow.nodes.document_collection import document_collection_node
from caseflow.nodes.verification import verification_node
from caseflow.nodes.insurance import insurance_node
from caseflow.nodes.escalation import escalation_node
from caseflow.nodes.status_report import status_report_node


# ── Routing functions ──────────────────────────────────────────────────────────

def route_doc_collection(state: dict[str, Any]) -> str:
    stage = state.get("current_stage", "doc_collection")
    if stage == "verification":
        return "verification"
    if stage == "escalated":
        return "escalation"
    return "doc_collection"  # still waiting


def route_verification(state: dict[str, Any]) -> str:
    stage = state.get("current_stage", "verification")
    if stage == "insurance":
        return "insurance"
    return "escalation"


def route_insurance(state: dict[str, Any]) -> str:
    stage = state.get("current_stage", "insurance")
    if stage == "closed":
        return "status_report"
    if stage == "escalated":
        return "escalation"
    return "insurance"  # still waiting


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_graph(checkpointer=None):
    """Build and compile the CaseFlow state graph.

    Args:
        checkpointer: A BaseCheckpointSaver instance for crash-safe persistence.
                      Pass None for in-memory (tests / quick runs).
    """
    builder = StateGraph(CaseState)

    builder.add_node("intake", intake_node)
    builder.add_node("doc_collection", document_collection_node)
    builder.add_node("verification", verification_node)
    builder.add_node("insurance", insurance_node)
    builder.add_node("escalation", escalation_node)
    builder.add_node("status_report", status_report_node)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "doc_collection")

    builder.add_conditional_edges(
        "doc_collection",
        route_doc_collection,
        {
            "verification": "verification",
            "escalation": "escalation",
            "doc_collection": "doc_collection",
        },
    )

    builder.add_conditional_edges(
        "verification",
        route_verification,
        {
            "insurance": "insurance",
            "escalation": "escalation",
        },
    )

    builder.add_conditional_edges(
        "insurance",
        route_insurance,
        {
            "status_report": "status_report",
            "escalation": "escalation",
            "insurance": "insurance",
        },
    )

    builder.add_edge("escalation", END)
    builder.add_edge("status_report", END)

    return builder.compile(checkpointer=checkpointer)


def build_graph_with_postgres(database_url: str | None = None) -> Any:
    """Convenience: build graph with Postgres-backed crash-safe checkpointer."""
    url = database_url or os.environ.get(
        "DATABASE_URL",
        "postgresql://caseflow:caseflow@localhost:5432/caseflow",
    )
    checkpointer = PostgresCheckpointer(url)
    return build_graph(checkpointer=checkpointer)
