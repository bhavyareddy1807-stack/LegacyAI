"""Equivalence verification engine comparing COBOL and Java 21 outputs."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.testing.cobol_runner import DEFAULT_CASES_PATH, load_test_cases, run_cobol
from backend.testing.java_runner import run_java

_LEADING_ZERO_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_.])([+-]?)0+(\d+(?:\.\d+)?)(?![A-Za-z0-9_.])"
)


@dataclass(frozen=True)
class EquivalenceSuiteResult:
    """Aggregated equivalence test suite results."""

    passed: int
    failed: int
    total: int
    pass_rate: float
    test_results: list[dict[str, Any]]
    errors: list[str]


def normalize_output(text: str) -> str:
    """Normalize line endings, trailing spaces, and insignificant COBOL leading zeros."""
    unified_newlines = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized_lines: list[str] = []
    for line in unified_newlines.split("\n"):
        stripped = line.rstrip()
        normalized = _LEADING_ZERO_NUM_RE.sub(r"\1\2", stripped)
        normalized_lines.append(normalized)
    return "\n".join(normalized_lines).strip()


def outputs_match(cobol_out: str, java_out: str) -> bool:
    """Return True if COBOL and Java outputs are equivalent after normalization."""
    return normalize_output(cobol_out) == normalize_output(java_out)


def run_equivalence_suite(
    cobol_source: str,
    java_code: str,
    test_cases: list[dict[str, Any]] | None = None,
    cases_path: Path | str = DEFAULT_CASES_PATH,
) -> EquivalenceSuiteResult:
    """Execute all test cases on COBOL and Java and compare normalized outputs."""
    cases = test_cases if test_cases is not None else load_test_cases(cases_path)
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    passed = 0
    failed = 0

    for idx, case in enumerate(cases, start=1):
        case_id = str(case.get("case_id") or f"TC{idx:02d}")
        label = str(case.get("name") or case.get("description") or case_id)
        stdin_data = str(case.get("stdin", ""))
        expected_out = case.get("expected_output")

        start_time = time.perf_counter()
        cobol_res = run_cobol(
            cobol_source=cobol_source,
            stdin_data=stdin_data,
            expected_output=expected_out,
            cases_path=cases_path,
        )
        java_res = run_java(java_source=java_code, stdin_data=stdin_data)
        duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        cobol_out = cobol_res.stdout.strip()
        java_out = java_res.stdout.strip()

        if not cobol_res.success:
            status = "FAIL"
            failed += 1
            err = f"{case_id} COBOL error: {cobol_res.error or cobol_res.stderr}"
            errors.append(err)
            if not cobol_out:
                cobol_out = cobol_res.error or cobol_res.stderr.strip()
        elif not java_res.success:
            status = "FAIL"
            failed += 1
            err = f"{case_id} Java {java_res.stage} error: {java_res.error or java_res.stderr}"
            errors.append(err)
            if not java_out:
                java_out = java_res.error or java_res.stderr.strip()
        elif outputs_match(cobol_out, java_out):
            status = "PASS"
            passed += 1
        else:
            status = "FAIL"
            failed += 1
            errors.append(
                f"{case_id} output mismatch: expected {normalize_output(cobol_out)!r}, "
                f"got {normalize_output(java_out)!r}"
            )

        results.append(
            {
                "case_id": case_id,
                "label": label,
                "input": stdin_data.strip(),
                "cobol_out": cobol_out,
                "java_out": java_out,
                "status": status,
                "duration_ms": duration_ms,
            }
        )

    total = len(results)
    pass_rate = round((passed / total) * 100.0, 2) if total > 0 else 0.0
    return EquivalenceSuiteResult(
        passed=passed,
        failed=failed,
        total=total,
        pass_rate=pass_rate,
        test_results=results,
        errors=errors,
    )
