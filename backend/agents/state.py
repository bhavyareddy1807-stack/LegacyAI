"""LangGraph shared state definition for AI migration, review, and repair."""

from typing import Any, Dict, List, Optional, TypedDict


class AgentState(TypedDict):
    """State passed across migration, reviewer, and repair graph nodes."""

    cobol_code: str
    extracted_rules: List[Dict[str, Any]]
    risk_warnings: List[str]
    java_code: str
    traceability: List[Dict[str, Any]]
    review_findings: List[Dict[str, Any]]
    review_summary: str
    test_feedback: Optional[str]
    attempt_count: int
    repair_history: List[Dict[str, Any]]
    status: str
