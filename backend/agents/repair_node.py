"""Repair graph node applying bounded targeted patches to migrated Java code."""

from __future__ import annotations

import json
from typing import Optional

from backend.agents.llm_client import (
    OllamaClient,
    clean_code_output,
    is_fallback_cache_enabled,
)
from backend.agents.migration_node import extract_traceability
from backend.agents.prompts import REPAIR_SYSTEM_PROMPT, build_repair_prompt
from backend.agents.state import AgentState
from backend.schemas import TraceabilityItem, UnifiedResponse

MAX_ATTEMPTS = 2


def run_repair(
    cobol_code: str,
    java_code: str,
    extracted_rules: Optional[list] = None,
    findings: Optional[list] = None,
    test_errors: str = "",
    attempt_count: int = 0,
    client: Optional[OllamaClient] = None,
) -> UnifiedResponse:
    """Apply a bounded targeted Java patch when attempt_count < MAX_ATTEMPTS."""
    if attempt_count >= MAX_ATTEMPTS:
        return UnifiedResponse(
            success=False,
            stage="repair",
            status="failed",
            errors=[f"Max repair attempts ({MAX_ATTEMPTS}) reached"],
            data={"java_code": java_code, "attempt_count": attempt_count},
        )

    llm = client or OllamaClient()
    prompt = build_repair_prompt(
        cobol_code=cobol_code,
        extracted_rules=extracted_rules or [],
        java_code=java_code,
        findings=findings or [],
        test_errors=test_errors or "",
    )
    raw_output = llm.generate(prompt=prompt, system=REPAIR_SYSTEM_PROMPT)

    repaired_java = ""
    repair_note = "Applied targeted patch"
    fallback_traceability = None
    if is_fallback_cache_enabled():
        try:
            cached = json.loads(raw_output)
        except json.JSONDecodeError:
            cached = None
        if isinstance(cached, dict):
            stage_payload = cached.get("repair") if isinstance(cached.get("repair"), dict) else cached
            if isinstance(stage_payload.get("data"), dict):
                repaired_java = clean_code_output(str(stage_payload["data"].get("java_code", "")))
                if stage_payload["data"].get("repair_note"):
                    repair_note = str(stage_payload["data"]["repair_note"])
            if isinstance(stage_payload.get("traceability"), list):
                fallback_traceability = [
                    TraceabilityItem(**item) for item in stage_payload["traceability"]
                ]

    if not repaired_java:
        repaired_java = clean_code_output(raw_output)

    traceability = extract_traceability(repaired_java, extracted_rules)
    if not traceability and fallback_traceability:
        traceability = fallback_traceability

    next_attempt = attempt_count + 1
    return UnifiedResponse(
        success=True,
        stage="repair",
        status="completed",
        data={
            "java_code": repaired_java,
            "attempt_count": next_attempt,
            "repair_note": repair_note,
        },
        traceability=traceability,
    )


def repair_node(
    state: AgentState,
    client: Optional[OllamaClient] = None,
) -> AgentState:
    """LangGraph node wrapper around run_repair."""
    current_attempts = int(state.get("attempt_count", 0))
    response = run_repair(
        cobol_code=state.get("cobol_code", ""),
        java_code=state.get("java_code", ""),
        extracted_rules=state.get("extracted_rules", []),
        findings=state.get("review_findings", []),
        test_errors=state.get("test_feedback") or "",
        attempt_count=current_attempts,
        client=client,
    )

    updated: AgentState = dict(state)  # type: ignore[assignment]
    if not response.success:
        updated["status"] = response.status
        return updated

    next_attempt = int(response.data.get("attempt_count", current_attempts + 1))
    history = list(state.get("repair_history", []))
    history.append(
        {
            "attempt": next_attempt,
            "notes": response.data.get("repair_note", "Applied targeted patch"),
        }
    )

    updated["java_code"] = str(response.data.get("java_code", "")) or state.get("java_code", "")
    if response.traceability:
        updated["traceability"] = [item.model_dump() for item in response.traceability]
    updated["attempt_count"] = next_attempt
    updated["repair_history"] = history
    updated["status"] = response.status
    return updated
