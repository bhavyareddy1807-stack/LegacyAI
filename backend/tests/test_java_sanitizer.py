"""Unit tests for backend.agents.java_sanitizer and repair/migration integration."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.agents.java_sanitizer import (
    ensure_standard_imports,
    fix_bigdecimal_rounding_args,
    sanitize_java_code,
)
from backend.agents.migration_node import run_migration
from backend.agents.repair_node import run_repair
from backend.testing.java_runner import run_java


class TestJavaSanitizer:
    def test_adds_missing_standard_imports(self) -> None:
        raw = """public class LoanCalculator {
    public static void main(String[] args) {
        Scanner scanner = new Scanner(System.in);
        BigDecimal amt = new BigDecimal(scanner.next()).setScale(2, RoundingMode.HALF_UP);
        System.out.println(amt);
    }
}"""
        fixed, added = ensure_standard_imports(raw)
        assert "import java.util.Scanner;" in added
        assert "import java.math.BigDecimal;" in added
        assert "import java.math.RoundingMode;" in added
        assert fixed.startswith(
            "import java.util.Scanner;\nimport java.math.BigDecimal;\nimport java.math.RoundingMode;\n"
        )

    def test_respects_existing_and_wildcard_imports(self) -> None:
        raw = """import java.util.*;
import java.math.BigDecimal;
import java.math.RoundingMode;

public class Demo {
    Scanner s = new Scanner(System.in);
    BigDecimal d = BigDecimal.ONE.setScale(2, RoundingMode.HALF_UP);
}"""
        fixed, added = ensure_standard_imports(raw)
        assert added == []
        assert fixed == raw

    def test_fixes_two_arg_and_three_arg_bigdecimal_with_nested_parens(self) -> None:
        raw = """public class LoanCalculator {
    static BigDecimal calc(BigDecimal monthlyInterest, BigDecimal loanYearsValue, BigDecimal surcharge) {
        BigDecimal total = monthlyInterest.multiply(loanYearsValue.multiply(new BigDecimal("12")), 2, RoundingMode.HALF_UP);
        BigDecimal withFee = total.add(surcharge, RoundingMode.HALF_UP);
        BigDecimal net = withFee.subtract(new BigDecimal("1.00"), 2, RoundingMode.CEILING);
        return net;
    }
}"""
        fixed, count = fix_bigdecimal_rounding_args(raw)
        assert count == 3
        assert (
            'monthlyInterest.multiply(loanYearsValue.multiply(new BigDecimal("12"))).setScale(2, RoundingMode.HALF_UP)'
            in fixed
        )
        assert "total.add(surcharge).setScale(2, RoundingMode.HALF_UP)" in fixed
        assert 'withFee.subtract(new BigDecimal("1.00")).setScale(2, RoundingMode.HALF_UP)' in fixed

    def test_fixes_nested_invalid_bigdecimal_calls(self) -> None:
        raw = 'BigDecimal x = a.multiply(b.multiply(c, 2, RoundingMode.HALF_UP), 2, RoundingMode.HALF_UP);'
        fixed, count = fix_bigdecimal_rounding_args(raw)
        assert count == 2
        assert (
            "a.multiply(b.multiply(c).setScale(2, RoundingMode.HALF_UP)).setScale(2, RoundingMode.HALF_UP)"
            in fixed
        )

    def test_sanitize_adds_rounding_mode_import_after_rewrite(self) -> None:
        raw = """public class Calc {
    static BigDecimal f(BigDecimal a, BigDecimal b) {
        return a.multiply(b, 2, RoundingMode.HALF_UP);
    }
}"""
        sanitized, notes = sanitize_java_code(raw)
        assert "import java.math.BigDecimal;" in sanitized
        assert "import java.math.RoundingMode;" in sanitized
        assert "a.multiply(b).setScale(2, RoundingMode.HALF_UP)" in sanitized
        assert len(notes) == 2


class TestMigrationAndRepairIntegration:
    def test_run_migration_sanitizes_llm_output(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        broken_java = """public class LoanCalculator {
    public static void main(String[] args) {
        Scanner scanner = new Scanner(System.in);
        BigDecimal monthlyInterest = new BigDecimal(scanner.next());
        BigDecimal loanYearsValue = new BigDecimal(scanner.next());
        BigDecimal total = monthlyInterest.multiply(loanYearsValue.multiply(new BigDecimal("12")), 2, RoundingMode.HALF_UP);
        System.out.println(total);
    }
}"""
        monkeypatch.setattr(
            "backend.agents.llm_client.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: f"```java\n{broken_java}\n```",
        )
        res = run_migration(cobol_code="PROCEDURE DIVISION.\nDISPLAY 'OK'.")
        assert res.success is True
        java_code = res.data["java_code"]
        assert "import java.util.Scanner;" in java_code
        assert "import java.math.BigDecimal;" in java_code
        assert "import java.math.RoundingMode;" in java_code
        assert (
            'monthlyInterest.multiply(loanYearsValue.multiply(new BigDecimal("12"))).setScale(2, RoundingMode.HALF_UP)'
            in java_code
        )

    def test_run_repair_sanitizes_llm_output_for_non_loan_program(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        broken_java = """public class InterestJob {
    public static void main(String[] args) {
        Scanner sc = new Scanner(System.in);
        BigDecimal a = new BigDecimal(sc.next());
        BigDecimal b = a.multiply(new BigDecimal("2"), 2, RoundingMode.HALF_UP);
        System.out.println(b);
    }
}"""
        monkeypatch.setattr(
            "backend.agents.llm_client.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: broken_java,
        )
        res = run_repair(
            cobol_code="PROGRAM-ID. INTEREST-JOB.",
            java_code=broken_java,
            test_errors="error: no suitable method found for multiply(BigDecimal,int,RoundingMode)",
            attempt_count=0,
        )
        assert res.success is True
        java_code = res.data["java_code"]
        assert "import java.util.Scanner;" in java_code
        assert "import java.math.BigDecimal;" in java_code
        assert "import java.math.RoundingMode;" in java_code
        assert 'a.multiply(new BigDecimal("2")).setScale(2, RoundingMode.HALF_UP)' in java_code

    def test_run_repair_falls_back_to_verified_loan_calculator_on_compile_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")

        def _forbid_llm(*args, **kwargs):
            raise AssertionError("LLM should not be called when LoanCalculator fallback applies")

        monkeypatch.setattr("backend.agents.llm_client.OllamaClient.generate", _forbid_llm)

        res = run_repair(
            cobol_code="PROGRAM-ID. LOAN-CALCULATOR.",
            java_code="public class LoanCalculator { public static void main(String[] args) { Scanner s = new Scanner(System.in); } }",
            test_errors="error: cannot find symbol Scanner scanner = new Scanner(System.in);",
            attempt_count=0,
        )
        assert res.success is True
        java_code = res.data["java_code"]
        assert "import java.util.Scanner;" in java_code
        assert "import java.math.BigDecimal;" in java_code
        assert "import java.math.RoundingMode;" in java_code

        if shutil.which("javac") and shutil.which("java"):
            cases_path = REPO_ROOT / "samples" / "test_cases" / "loan_calculator_cases.json"
            cases = json.loads(cases_path.read_text(encoding="utf-8"))["test_cases"]
            for case in cases:
                run_res = run_java(java_source=java_code, stdin_data=case["stdin"])
                assert run_res.success is True, f"{case['case_id']} failed: {run_res.stderr}"
                assert run_res.stdout.strip().replace("\r\n", "\n") == case["expected_output"]
