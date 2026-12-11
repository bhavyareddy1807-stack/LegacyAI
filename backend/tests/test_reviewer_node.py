"""Unit tests for backend.agents.reviewer_node using mocked LLM responses."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.agents.reviewer_node import run_review
from backend.schemas import UnifiedResponse

COBOL_WITH_GE = """       IF LOAN-SCORE >= 700
           MOVE 0.045 TO INTEREST-RATE
       END-IF."""

BUGGY_JAVA_WITH_GT = """import java.math.BigDecimal;

public class LoanCalculator {
    // [TRACE: PARA=CALC-RATE | LINES=10-12 | RULE=R1]
    public static BigDecimal calcRate(int loanScore) {
        if (loanScore > 700) {
            return new BigDecimal("0.045");
        }
        return new BigDecimal("0.065");
    }
}"""


def test_run_review_detects_boundary_bug_and_returns_warning_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
    mock_review_json = json.dumps(
        {
            "summary": "Boundary parity defect found on credit score threshold.",
            "findings": [
                {
                    "severity": "CRITICAL",
                    "category": "Logic",
                    "rule_id": "R1",
                    "cobol_line": 1,
                    "java_line": 6,
                    "issue": "Java uses '>' instead of '>=' for LOAN-SCORE >= 700.",
                    "suggested_fix": "Change `loanScore > 700` to `loanScore >= 700`.",
                }
            ],
        }
    )
    monkeypatch.setattr(
        "backend.agents.llm_client.OllamaClient.generate",
        lambda self, prompt, system=None, **kwargs: f"```json\n{mock_review_json}\n```",
    )

    response = run_review(
        cobol_code=COBOL_WITH_GE,
        extracted_rules=[
            {
                "rule_id": "R1",
                "cobol_paragraph": "CALC-RATE",
                "rule_summary": "Score >= 700 qualifies for 4.5% rate.",
            }
        ],
        java_code=BUGGY_JAVA_WITH_GT,
    )

    assert isinstance(response, UnifiedResponse)
    assert response.success is True
    assert response.stage == "review"
    assert response.status == "warning"
    assert response.data["summary"] == "Boundary parity defect found on credit score threshold."
    assert len(response.data["findings"]) == 1

    finding = response.data["findings"][0]
    assert finding["severity"] in {"CRITICAL", "WARNING"}
    assert finding["cobol_line"] == 1
    assert finding["java_line"] == 6
    assert ">" in finding["issue"]
    assert len(response.traceability) == 1
    assert response.traceability[0].java_lines == [5, 10]


def test_run_review_returns_completed_when_only_info_findings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
    mock_review_json = json.dumps(
        {
            "summary": "All logic and rounding checks passed.",
            "findings": [
                {
                    "severity": "INFO",
                    "category": "Precision",
                    "rule_id": "R1",
                    "cobol_line": 1,
                    "java_line": 6,
                    "issue": "BigDecimal RoundingMode.HALF_UP used consistently.",
                    "suggested_fix": "None required.",
                }
            ],
        }
    )
    monkeypatch.setattr(
        "backend.agents.llm_client.OllamaClient.generate",
        lambda self, prompt, system=None, **kwargs: mock_review_json,
    )

    response = run_review(
        cobol_code=COBOL_WITH_GE,
        extracted_rules=[],
        java_code=BUGGY_JAVA_WITH_GT,
    )

    assert response.success is True
    assert response.stage == "review"
    assert response.status == "completed"
    assert len(response.data["findings"]) == 1
