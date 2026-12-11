"""LangGraph StateGraph wiring migrate -> review -> conditional repair loop."""

from __future__ import annotations

from typing import Optional

from langgraph.graph import END, StateGraph

from backend.agents.migration_node import migration_node
from backend.agents.repair_node import MAX_ATTEMPTS, repair_node
from backend.agents.reviewer_node import reviewer_node
from backend.agents.state import AgentState


def should_repair(state: AgentState) -> str:
    """Route to 'repair' when any CRITICAL finding exists and attempt_count < 2."""
    findings = state.get("review_findings") or []
    attempt_count = int(state.get("attempt_count", 0))
    has_critical = any(
        isinstance(item, dict)
        and str(item.get("severity", "")).strip().upper() == "CRITICAL"
        for item in findings
    )
    if has_critical and attempt_count < MAX_ATTEMPTS:
        return "repair"
    return END


def build_agent_graph():
    """Construct and compile the migration, review, and repair StateGraph."""
    workflow = StateGraph(AgentState)
    workflow.add_node("migrate", migration_node)
    workflow.add_node("review", reviewer_node)
    workflow.add_node("repair", repair_node)

    workflow.set_entry_point("migrate")
    workflow.add_edge("migrate", "review")
    workflow.add_conditional_edges(
        "review",
        should_repair,
        {
            "repair": "repair",
            END: END,
        },
    )
    workflow.add_edge("repair", "review")
    return workflow.compile()


compiled_graph = build_agent_graph()


def run_full_agent_pipeline(
    cobol_code: str,
    extracted_rules: Optional[list] = None,
    risk_warnings: Optional[list] = None,
) -> dict:
    """Execute the compiled LangGraph pipeline and return the final state dict."""
    initial_state: AgentState = {
        "cobol_code": cobol_code,
        "extracted_rules": list(extracted_rules or []),
        "risk_warnings": list(risk_warnings or []),
        "java_code": "",
        "traceability": [],
        "review_findings": [],
        "review_summary": "",
        "test_feedback": None,
        "attempt_count": 0,
        "repair_history": [],
        "status": "initialized",
    }
    result = compiled_graph.invoke(initial_state)
    return dict(result)
