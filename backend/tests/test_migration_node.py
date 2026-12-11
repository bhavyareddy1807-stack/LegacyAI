"""Unit tests for backend.agents.migration_node and POST /api/migrate."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.agents.migration_node import extract_traceability, run_migration
from backend.main import app
from backend.schemas import TraceabilityItem, UnifiedResponse

MOCK_FENCED_JAVA = """```java
import java.math.BigDecimal;
import java.math.RoundingMode;

public class LoanCalculator {
    // [TRACE: PARA=CALC-RATE | LINES=20-28 | RULE=R1]
    public static BigDecimal calcRate(BigDecimal annualRate) {
        return annualRate.divide(BigDecimal.valueOf(1200), 10, RoundingMode.HALF_UP);
    }

    public static void main(String[] args) {
        BigDecimal rate = calcRate(new BigDecimal(args[0]));
        System.out.println("RATE=" + rate);
    }
}
```"""


class TestExtractTraceability:
    """Tests for 1-based traceability extraction from inline comments."""

    def test_parses_trace_comment_with_exact_1_based_java_lines(self) -> None:
        clean_java = "\n".join(MOCK_FENCED_JAVA.splitlines()[1:-1])
        rules = [
            {
                "rule_id": "R1",
                "cobol_paragraph": "CALC-RATE",
                "rule_summary": "Convert annual rate to monthly decimal rate.",
            }
        ]

        items = extract_traceability(clean_java, extracted_rules=rules)

        assert len(items) == 1
        item = items[0]
        assert isinstance(item, TraceabilityItem)
        assert item.cobol_paragraph == "CALC-RATE"
        assert item.cobol_lines == [20, 28]
        assert item.java_method == "calcRate"
        # Line 5 is the // [TRACE: ...] comment; lines 6..8 are calcRate(...) { ... }.
        assert item.java_lines == [6, 8]
        assert item.rule_summary == "Convert annual rate to monthly decimal rate."


class TestRunMigrationAndEndpoint:
    """Tests for run_migration and POST /api/migrate using a mocked LLM."""

    def test_run_migration_strips_fences_and_extracts_traceability(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.agents.llm_client.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: MOCK_FENCED_JAVA,
        )

        rules = [
            {
                "rule_id": "R1",
                "cobol_paragraph": "CALC-RATE",
                "summary": "Monthly interest rate division with HALF_UP.",
            }
        ]
        response = run_migration(
            cobol_code="CALC-RATE.\n    DIVIDE ANN-RATE BY 1200 GIVING MON-RATE.",
            extracted_rules=rules,
        )

        assert isinstance(response, UnifiedResponse)
        assert response.success is True
        assert response.stage == "migration"
        assert response.status == "completed"
        java_code = response.data["java_code"]
        assert not java_code.startswith("```")
        assert not java_code.endswith("```")
        assert "public static BigDecimal calcRate" in java_code
        assert len(response.traceability) == 1
        assert response.traceability[0].cobol_paragraph == "CALC-RATE"
        assert response.traceability[0].cobol_lines == [20, 28]
        assert response.traceability[0].java_lines == [6, 8]
        assert response.traceability[0].rule_summary == "Monthly interest rate division with HALF_UP."

    def test_post_api_migrate_returns_200_and_valid_unified_response(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.agents.llm_client.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: MOCK_FENCED_JAVA,
        )

        client = TestClient(app)
        res = client.post(
            "/api/migrate",
            json={
                "file_name": "loan_calculator.cbl",
                "cobol_code": "PROCEDURE DIVISION.\nCALC-RATE.\n    DISPLAY 'OK'.",
                "extracted_rules": [
                    {
                        "rule_id": "R1",
                        "cobol_paragraph": "CALC-RATE",
                        "rule_summary": "Calculates monthly rate.",
                    }
                ],
            },
        )

        assert res.status_code == 200
        validated = UnifiedResponse.model_validate(res.json())
        assert validated.success is True
        assert validated.stage == "migration"
        assert validated.status == "completed"
        assert "```" not in validated.data["java_code"]
        assert validated.traceability[0].java_lines == [6, 8]

    def test_post_api_migrate_reads_file_or_returns_clean_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.agents.llm_client.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: MOCK_FENCED_JAVA,
        )

        client = TestClient(app)

        missing = client.post(
            "/api/migrate",
            json={"repo_path": str(tmp_path), "file_name": "missing.cbl"},
        )
        assert missing.status_code == 200
        missing_body = UnifiedResponse.model_validate(missing.json())
        assert missing_body.success is False
        assert missing_body.status == "failed"
        assert len(missing_body.errors) == 1

        cbl_file = tmp_path / "sample.cbl"
        cbl_file.write_text("PROCEDURE DIVISION.\nDISPLAY 'HELLO'.\n", encoding="utf-8")

        from_file = client.post(
            "/api/migrate",
            json={"repo_path": str(tmp_path), "file_name": "sample.cbl"},
        )
        assert from_file.status_code == 200
        from_file_body = UnifiedResponse.model_validate(from_file.json())
        assert from_file_body.success is True
        assert from_file_body.traceability[0].java_lines == [6, 8]
