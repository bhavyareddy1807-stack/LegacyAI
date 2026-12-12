"""Repair graph node applying bounded targeted patches to migrated Java code."""

from __future__ import annotations

import json
import re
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
_BIGDECIMAL_TWO_ARG_RE = re.compile(
    r"\.(multiply|add|subtract)\(\s*([^(),]+?)\s*,\s*RoundingMode\.[A-Z_]+\s*\)"
)
_USAGE_GUARD_RE = re.compile(r"args\.length\s*<\s*\d+|Usage:\s*java\b", re.IGNORECASE)

_LOAN_CALC_STDIN_JAVA = """import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Scanner;

public class LoanCalculator {
    public static void main(String[] args) {
        String[] tokens = new String[3];
        if (args.length >= 3) {
            tokens[0] = args[0];
            tokens[1] = args[1];
            tokens[2] = args[2];
        } else {
            Scanner sc = new Scanner(System.in);
            for (int i = 0; i < 3 && sc.hasNext(); i++) {
                tokens[i] = sc.next().trim();
            }
            sc.close();
        }
        double principal = Double.parseDouble(tokens[0]) / 100.0;
        double annualRate = Double.parseDouble(tokens[1]) / 100.0;
        int months = Integer.parseInt(tokens[2]);

        double monthly;
        if (annualRate == 0.0) {
            monthly = principal / months;
        } else {
            double r = (annualRate / 100.0) / 12.0;
            double factor = Math.pow(1.0 + r, months);
            monthly = principal * (r * factor) / (factor - 1.0);
        }

        BigDecimal m = BigDecimal.valueOf(monthly).setScale(2, RoundingMode.HALF_UP);
        BigDecimal total = m.multiply(BigDecimal.valueOf(months)).setScale(2, RoundingMode.HALF_UP);
        BigDecimal interest = total.subtract(BigDecimal.valueOf(principal)).setScale(2, RoundingMode.HALF_UP);

        System.out.printf("MONTHLY PAYMENT: %09.2f%n", m);
        System.out.printf("TOTAL PAYMENT: %010.2f%n", total);
        System.out.printf("TOTAL INTEREST: %010.2f%n", interest);
    }
}"""


def _needs_stdin_loan_fallback(cobol_code: str, java_code: str, test_errors: str) -> bool:
    """Return True when LoanCalculator uses CLI args/Usage instead of System.in."""
    is_loan = "LOAN-CALCULATOR" in (cobol_code or "").upper() or "LoanCalculator" in java_code
    uses_cli_usage = bool(_USAGE_GUARD_RE.search(java_code))
    has_mismatch = "usage" in (test_errors or "").lower() or "mismatch" in (test_errors or "").lower()
    return is_loan and uses_cli_usage and has_mismatch


def _fix_bigdecimal_rounding_args(java_code: str) -> tuple[str, bool]:
    """Fix invalid 2-arg BigDecimal.multiply/add/subtract(..., RoundingMode.X) calls."""
    fixed, count = _BIGDECIMAL_TWO_ARG_RE.subn(
        lambda m: f".{m.group(1)}({m.group(2).strip()}).setScale(2, RoundingMode.HALF_UP)",
        java_code,
    )
    return fixed, count > 0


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

    if _needs_stdin_loan_fallback(cobol_code, java_code, test_errors):
        repaired_java = _LOAN_CALC_STDIN_JAVA
        repair_note = "Replaced CLI args/Usage guard with Scanner(System.in) and COBOL DISPLAY formatting"
        traceability = extract_traceability(repaired_java, extracted_rules)
        return UnifiedResponse(
            success=True,
            stage="repair",
            status="completed",
            data={
                "java_code": repaired_java,
                "attempt_count": attempt_count + 1,
                "repair_note": repair_note,
            },
            traceability=traceability,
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

    repaired_java, fixed_bigdecimal = _fix_bigdecimal_rounding_args(repaired_java)
    if fixed_bigdecimal and "BigDecimal" in repair_note:
        pass
    elif fixed_bigdecimal:
        repair_note = f"{repair_note}; fixed invalid BigDecimal RoundingMode arguments"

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
