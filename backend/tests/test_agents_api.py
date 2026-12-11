"""API tests for /api/migrate, /api/review, /api/repair, and /api/agents/run-all."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.main import app
from backend.schemas import UnifiedResponse

MIGRATED_JAVA = """import java.math.BigDecimal;

public class LoanCalculator {
    // [TRACE: PARA=CALC-RATE | LINES=10-15 | RULE=R1]
    public static BigDecimal calcRate(int score) {
        if (score >= 700) {
            return new BigDecimal("0.045");
        }
        return new BigDecimal("0.065");
    }
}"""


def test_migrate_review_and_bounded_repair_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
    client = TestClient(app)

    # 1. POST /api/migrate
    monkeypatch.setattr(
        "backend.agents.llm_client.OllamaClient.generate",
        lambda self, prompt, system=None, **kwargs: f"```java\n{MIGRATED_JAVA}\n```",
    )
    migrate_res = client.post(
        "/api/migrate",
        json={
            "file_name": "loan_calculator.cbl",
            "cobol_code": "IF SCORE >= 700 MOVE 0.045 TO RATE.",
            "extracted_rules": [{"rule_id": "R1", "rule_summary": "Rate tier"}],
        },
    )
    assert migrate_res.status_code == 200
    migrate_body = UnifiedResponse.model_validate(migrate_res.json())
    assert migrate_body.success is True
    assert migrate_body.stage == "migration"
    assert migrate_body.status == "completed"
    assert "calcRate" in migrate_body.data["java_code"]

    # 2. POST /api/review
    review_payload = json.dumps(
        {
            "summary": "Found one critical boundary mismatch.",
            "findings": [
                {
                    "severity": "CRITICAL",
                    "category": "Logic",
                    "rule_id": "R1",
                    "cobol_line": 1,
                    "java_line": 6,
                    "issue": "Boundary operator mismatch.",
                    "suggested_fix": "Use >= 700.",
                }
            ],
        }
    )
    monkeypatch.setattr(
        "backend.agents.llm_client.OllamaClient.generate",
        lambda self, prompt, system=None, **kwargs: review_payload,
    )
    review_res = client.post(
        "/api/review",
        json={
            "cobol_code": "IF SCORE >= 700 MOVE 0.045 TO RATE.",
            "java_code": MIGRATED_JAVA,
            "extracted_rules": [{"rule_id": "R1", "rule_summary": "Rate tier"}],
        },
    )
    assert review_res.status_code == 200
    review_body = UnifiedResponse.model_validate(review_res.json())
    assert review_body.success is True
    assert review_body.stage == "review"
    assert review_body.status == "warning"
    assert review_body.data["findings"][0]["severity"] == "CRITICAL"

    # 3. POST /api/repair (succeeds when attempt_count < 2)
    monkeypatch.setattr(
        "backend.agents.llm_client.OllamaClient.generate",
        lambda self, prompt, system=None, **kwargs: MIGRATED_JAVA,
    )
    repair_ok = client.post(
        "/api/repair",
        json={
            "cobol_code": "IF SCORE >= 700 MOVE 0.045 TO RATE.",
            "java_code": MIGRATED_JAVA,
            "findings": review_body.data["findings"],
            "attempt_count": 0,
        },
    )
    assert repair_ok.status_code == 200
    repair_ok_body = UnifiedResponse.model_validate(repair_ok.json())
    assert repair_ok_body.success is True
    assert repair_ok_body.stage == "repair"
    assert repair_ok_body.status == "completed"
    assert repair_ok_body.data["attempt_count"] == 1
    assert repair_ok_body.data["repair_note"] == "Applied targeted patch"

    # 4. POST /api/repair strictly stops when attempt_count >= 2 without calling LLM
    def _forbid_llm(*args: Any, **kwargs: Any) -> str:
        raise AssertionError("LLM should not be called when attempt_count >= 2")

    monkeypatch.setattr("backend.agents.llm_client.OllamaClient.generate", _forbid_llm)
    repair_stopped = client.post(
        "/api/repair",
        json={
            "cobol_code": "IF SCORE >= 700 MOVE 0.045 TO RATE.",
            "java_code": MIGRATED_JAVA,
            "findings": review_body.data["findings"],
            "attempt_count": 2,
        },
    )
    assert repair_stopped.status_code == 200
    stopped_body = UnifiedResponse.model_validate(repair_stopped.json())
    assert stopped_body.success is False
    assert stopped_body.stage == "repair"
    assert stopped_body.status == "failed"
    assert stopped_body.errors == ["Max repair attempts (2) reached"]
    assert stopped_body.data["attempt_count"] == 2
    assert stopped_body.data["java_code"] == MIGRATED_JAVA


def test_fallback_cache_end_to_end_across_all_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USE_FALLBACK_CACHE", "true")

    def _forbid_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("httpx.Client should not be called when USE_FALLBACK_CACHE=true")

    monkeypatch.setattr("backend.agents.llm_client.httpx.Client", _forbid_network)
    client = TestClient(app)

    # /api/migrate in fallback mode
    mig_res = client.post(
        "/api/migrate",
        json={"file_name": "loan_calculator.cbl", "cobol_code": "PROCEDURE DIVISION."},
    )
    assert mig_res.status_code == 200
    mig_body = UnifiedResponse.model_validate(mig_res.json())
    assert mig_body.success is True
    assert mig_body.stage == "migration"
    assert mig_body.status == "completed"
    assert "// [TRACE:" in mig_body.data["java_code"]
    assert len(mig_body.traceability) == 3

    # /api/review in fallback mode
    rev_res = client.post(
        "/api/review",
        json={
            "cobol_code": "PROCEDURE DIVISION.",
            "java_code": mig_body.data["java_code"],
        },
    )
    assert rev_res.status_code == 200
    rev_body = UnifiedResponse.model_validate(rev_res.json())
    assert rev_body.success is True
    assert rev_body.stage == "review"
    assert rev_body.status == "warning"
    assert rev_body.data["findings"][0]["severity"] == "CRITICAL"

    # /api/repair in fallback mode
    rep_res = client.post(
        "/api/repair",
        json={
            "cobol_code": "PROCEDURE DIVISION.",
            "java_code": mig_body.data["java_code"],
            "findings": rev_body.data["findings"],
            "attempt_count": 0,
        },
    )
    assert rep_res.status_code == 200
    rep_body = UnifiedResponse.model_validate(rep_res.json())
    assert rep_body.success is True
    assert rep_body.stage == "repair"
    assert rep_body.data["attempt_count"] == 1
    assert "creditScore >= 750" in rep_body.data["java_code"]

    # /api/agents/run-all in fallback mode (Migrate -> Review -> Repair -> Review -> END)
    run_all_res = client.post(
        "/api/agents/run-all",
        json={"file_name": "loan_calculator.cbl", "cobol_code": "PROCEDURE DIVISION."},
    )
    assert run_all_res.status_code == 200
    run_all_body = UnifiedResponse.model_validate(run_all_res.json())
    assert run_all_body.success is True
    assert run_all_body.stage == "pipeline"
    assert run_all_body.status == "completed"
    assert "creditScore >= 750" in run_all_body.data["java_code"]
    assert run_all_body.data["attempt_count"] == 1
    assert len(run_all_body.data["repair_history"]) == 1
    assert run_all_body.data["review_summary"]
    assert isinstance(run_all_body.data["findings"], list)
    assert len(run_all_body.traceability) == 3
