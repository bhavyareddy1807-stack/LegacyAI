"""Reviewer graph node auditing migrated Java code against COBOL and rules."""

from __future__ import annotations

from typing import Any, List, Optional

from backend.agents.llm_client import (
    OllamaClient,
    extract_json,
    is_fallback_cache_enabled,
)
from backend.agents.migration_node import extract_traceability
from backend.agents.prompts import REVIEWER_SYSTEM_PROMPT, build_reviewer_prompt
from backend.agents.state import AgentState
from backend.schemas import TraceabilityItem, UnifiedResponse


def _has_blocking_or_warning(findings: List[Any]) -> bool:
    """Return True if any finding has CRITICAL or WARNING severity."""
    for item in findings:
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity", "")).strip().upper()
        if severity in {"CRITICAL", "WARNING"}:
            return True
    return False


def run_review(
    cobol_code: str,
    extracted_rules: Optional[list] = None,
    java_code: str = "",
    client: Optional[OllamaClient] = None,
) -> UnifiedResponse:
    """Audit generated Java against COBOL and extracted rules."""
    llm = client or OllamaClient()
    prompt = build_reviewer_prompt(
        cobol_code=cobol_code,
        extracted_rules=extracted_rules or [],
        java_code=java_code,
    )
    raw_output = llm.generate(prompt=prompt, system=REVIEWER_SYSTEM_PROMPT)
    parsed = extract_json(raw_output)

    # Support pre-verified multi-stage fallback cache when USE_FALLBACK_CACHE=true.
    if is_fallback_cache_enabled() and isinstance(parsed.get("review"), dict):
        repaired_java = (
            parsed.get("repair", {}).get("data", {}).get("java_code", "")
            if isinstance(parsed.get("repair"), dict)
            else ""
        )
        if java_code.strip() and repaired_java.strip() and java_code.strip() == repaired_java.strip():
            traceability = extract_traceability(java_code, extracted_rules)
            return UnifiedResponse(
                success=True,
                stage="review",
                status="completed",
                data={
                    "summary": "All semantic parity and precision checks passed after repair.",
                    "findings": [],
                },
                traceability=traceability,
            )

        stage_payload = parsed["review"]
        stage_data = stage_payload.get("data", {}) if isinstance(stage_payload.get("data"), dict) else {}
        findings = stage_data.get("findings", []) if isinstance(stage_data.get("findings"), list) else []
        summary = str(stage_data.get("summary") or "Review completed.")
        status = str(
            stage_payload.get("status")
            or ("warning" if _has_blocking_or_warning(findings) else "completed")
        )
        traceability = extract_traceability(java_code, extracted_rules)
        if not traceability and isinstance(stage_payload.get("traceability"), list):
            traceability = [TraceabilityItem(**item) for item in stage_payload["traceability"]]
        return UnifiedResponse(
            success=bool(stage_payload.get("success", True)),
            stage="review",
            status=status,
            data={"summary": summary, "findings": findings},
            traceability=traceability,
        )

    payload = parsed.get("data", parsed) if isinstance(parsed.get("data"), dict) else parsed
    findings = parsed.get("findings")
    if not isinstance(findings, list):
        findings = payload.get("review_findings", [])
    if not isinstance(findings, list):
        findings = []

    summary = str(
        parsed.get("summary")
        or payload.get("review_summary")
        or "Review completed."
    )

    status = "warning" if _has_blocking_or_warning(findings) else "completed"

    traceability = extract_traceability(java_code, extracted_rules)
    if not traceability and isinstance(parsed.get("traceability"), list):
        traceability = [TraceabilityItem(**item) for item in parsed["traceability"]]

    return UnifiedResponse(
        success=True,
        stage="review",
        status=status,
        data={"summary": summary, "findings": findings},
        traceability=traceability,
    )


def reviewer_node(
    state: AgentState,
    client: Optional[OllamaClient] = None,
) -> AgentState:
    """LangGraph node wrapper around run_review."""
    response = run_review(
        cobol_code=state.get("cobol_code", ""),
        extracted_rules=state.get("extracted_rules", []),
        java_code=state.get("java_code", ""),
        client=client,
    )

    updated: AgentState = dict(state)  # type: ignore[assignment]
    updated["review_findings"] = list(response.data.get("findings", []))
    updated["review_summary"] = str(response.data.get("summary", ""))
    if response.traceability:
        updated["traceability"] = [item.model_dump() for item in response.traceability]
    updated["status"] = response.status
    return updated
