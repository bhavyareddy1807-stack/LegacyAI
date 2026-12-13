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

from fastapi.testclient import TestClient

from backend.agents.runtime import (
    AGENT_CACHE,
    align_public_class_name,
    ensure_standard_imports,
    extract_target_class_name,
    fix_bigdecimal_rounding_args,
    guard_scanner_reads,
    run_migration,
    run_repair,
    sanitize_java_code,
)
from backend.main import app
from backend.testing.java_runner import run_java
from backend.testing.semgrep_scanner import SemgrepScanResult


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
            "backend.agents.runtime.OllamaClient.generate",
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
            "backend.agents.runtime.OllamaClient.generate",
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

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _forbid_llm)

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


class TestArbitraryCobolPrograms:
    def test_class_alignment_and_scanner_guards(self) -> None:
        cobol = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PAYROLL-CALC.\n"
        target = extract_target_class_name(cobol_code=cobol, file_name="payroll_calc.cbl")
        assert target == "PayrollCalc"

        raw_java = """public class Main {
    public static void main(String[] args) {
        Scanner sc = new Scanner(System.in);
        int hours = sc.nextInt();
        BigDecimal rate = sc.nextBigDecimal();
        System.out.println(rate.multiply(BigDecimal.valueOf(hours), 2, RoundingMode.HALF_UP));
    }
}"""
        sanitized, notes = sanitize_java_code(raw_java, target_class_name=target)
        assert "public class PayrollCalc {" in sanitized
        assert "sc.hasNextInt() ? sc.nextInt() : 0" in sanitized
        assert "sc.hasNextBigDecimal() ? sc.nextBigDecimal() : BigDecimal.ZERO" in sanitized
        assert "import java.util.Scanner;" in sanitized
        assert "import java.math.BigDecimal;" in sanitized
        assert "import java.math.RoundingMode;" in sanitized
        assert len(notes) == 4

    def test_migrate_and_test_two_non_loan_cobol_programs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        # Program 1: DISPLAY-only program (LLM outputs generic class Main)
        display_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. PAYROLL-CALC.\n"
            "       PROCEDURE DIVISION.\n"
            "           DISPLAY \"GROSS=2200.00\".\n"
            "           STOP RUN.\n"
        )
        display_java = (
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            "        System.out.println(\"GROSS=2200.00\");\n"
            "    }\n"
            "}\n"
        )
        monkeypatch.setattr(
            "backend.agents.runtime.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: display_java,
        )

        client = TestClient(app)
        mig1 = client.post(
            "/api/migrate",
            json={"file_name": "payroll_calc.cbl", "cobol_code": display_cobol},
        )
        assert mig1.status_code == 200
        java1 = mig1.json()["data"]["java_code"]
        assert "public class PayrollCalc" in java1

        test1 = client.post(
            "/api/test",
            json={
                "file_name": "payroll_calc.cbl",
                "cobol_code": display_cobol,
                "java_code": java1,
            },
        )
        assert test1.status_code == 200
        t1_data = test1.json()["data"]
        assert t1_data["total"] == 4
        assert len(t1_data["test_results"]) == 4
        assert t1_data["test_results"][0]["case_id"] == "TC-01"
        if shutil.which("javac") and shutil.which("java"):
            assert "GROSS=2200.00" in t1_data["test_results"][0]["java_out"]

        # Program 2: ACCEPT + arithmetic + DISPLAY program
        accept_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. TAX-ENGINE.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-AMT PIC 9(5).\n"
            "       01 WS-PCT PIC 9(3).\n"
            "       01 WS-TAX PIC 9(7).\n"
            "       PROCEDURE DIVISION.\n"
            "           ACCEPT WS-AMT.\n"
            "           ACCEPT WS-PCT.\n"
            "           COMPUTE WS-TAX = WS-AMT * WS-PCT.\n"
            "           DISPLAY \"TAX=\" WS-TAX.\n"
            "           STOP RUN.\n"
        )
        accept_java = (
            "public class Solution {\n"
            "    public static void main(String[] args) {\n"
            "        Scanner sc = new Scanner(System.in);\n"
            "        int amt = sc.nextInt();\n"
            "        int pct = sc.nextInt();\n"
            "        System.out.println(\"TAX=\" + (amt * pct));\n"
            "    }\n"
            "}\n"
        )
        monkeypatch.setattr(
            "backend.agents.runtime.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: accept_java,
        )

        mig2 = client.post(
            "/api/migrate",
            json={"file_name": "tax_engine.cbl", "cobol_code": accept_cobol},
        )
        assert mig2.status_code == 200
        java2 = mig2.json()["data"]["java_code"]
        assert "public class TaxEngine" in java2
        assert "import java.util.Scanner;" in java2
        assert "hasNextInt" in java2

        test2 = client.post(
            "/api/test",
            json={
                "file_name": "tax_engine.cbl",
                "cobol_code": accept_cobol,
                "java_code": java2,
            },
        )
        assert test2.status_code == 200
        t2_data = test2.json()["data"]
        assert t2_data["total"] == 4
        assert len(t2_data["test_results"]) == 4
        assert t2_data["test_results"][0]["case_id"] == "TC-01"
        if shutil.which("javac") and shutil.which("java"):
            # Synthesized stdin starts with 100\n5 -> 100 * 5 = 500
            assert "TAX=500" in t2_data["test_results"][0]["java_out"]

    def test_hello_world_does_not_trigger_loan_fallback_and_passes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from backend.agents.runtime import _needs_stdin_loan_fallback

        hello_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. HELLO.\n"
            "       PROCEDURE DIVISION.\n"
            '           DISPLAY "HELLO WORLD".\n'
            "           STOP RUN.\n"
        )
        # Even if LLM hallucinated LoanCalculator, _needs_stdin_loan_fallback must be False for HELLO
        assert (
            _needs_stdin_loan_fallback(
                hello_cobol,
                "public class LoanCalculator {}",
                "error: compilation failed",
            )
            is False
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )
        hello_java = (
            "public class Main {\n"
            "    public static void main(String[] args) {\n"
            '        System.out.println("HELLO WORLD");\n'
            "    }\n"
            "}\n"
        )
        monkeypatch.setattr(
            "backend.agents.runtime.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: hello_java,
        )

        client = TestClient(app)
        mig = client.post(
            "/api/migrate",
            json={"file_name": "pasted_program.cbl", "cobol_code": hello_cobol},
        )
        assert mig.status_code == 200
        java_out_code = mig.json()["data"]["java_code"]
        assert "public class Hello" in java_out_code
        assert "Scanner" not in java_out_code
        assert 'System.out.println("HELLO WORLD");' in java_out_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "pasted_program.cbl",
                "cobol_code": hello_cobol,
                "java_code": java_out_code,
            },
        )
        assert test_res.status_code == 200
        t_data = test_res.json()["data"]
        assert t_data["total"] == 4
        assert t_data["test_results"][0]["case_id"] == "TC-01"
        if shutil.which("javac") and shutil.which("java"):
            assert t_data["test_results"][0]["java_out"] == "HELLO WORLD"
        assert t_data["test_results"][0]["input"] == ""

    def test_report_test_cbl_compiles_and_passes_with_empty_stdin(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx

        report_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. REPORT-TEST.\n"
            "       DATA DIVISION.\n"
            "       FILE SECTION.\n"
            "       FD TEST-INPUT-FILE.\n"
            "       01 IN-REC PIC X(40).\n"
            "       WORKING-STORAGE SECTION.\n"
            '       01 WS-EOF PIC X VALUE "N".\n'
            "       REPORT SECTION.\n"
            "       RD TEST-REPORT\n"
            "          PAGE LIMIT IS 60 LINES.\n"
            "       01 DETAIL-LINE TYPE IS DETAIL.\n"
            "       PROCEDURE DIVISION.\n"
            "       MAIN-PARA.\n"
            "           OPEN INPUT TEST-INPUT-FILE.\n"
            "           INITIATE TEST-REPORT.\n"
            "           GENERATE DETAIL-LINE.\n"
            "           TERMINATE TEST-REPORT.\n"
            "           CLOSE TEST-INPUT-FILE.\n"
            '           MOVE "Y" TO WS-EOF.\n'
            "           STOP RUN.\n"
            "       END PROGRAM REPORT-TEST.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError("offline", request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"))

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "report_test.cbl", "cobol_code": report_cobol},
        )
        assert mig_res.status_code == 200
        mig_body = mig_res.json()
        assert mig_body["success"] is True
        java_code = mig_body["data"]["java_code"]
        assert "public class ReportTest" in java_code
        assert "open =" not in java_code
        assert "fdTestInputFile =" not in java_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "report_test.cbl",
                "cobol_code": report_cobol,
                "java_code": java_code,
            },
        )
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["errors"] == []
        assert t_body["data"]["total"] == 4
        assert t_body["data"]["test_results"][0]["input"] == ""
        if shutil.which("javac") and shutil.which("java"):
            assert t_body["success"] is True
            assert t_body["data"]["passed"] == 4

    def test_atm_interactive_loop_terminates_fast_with_loop_guard_and_menu_exit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import time
        import httpx

        atm_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. ATM-MENU.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-CHOICE PIC 9 VALUE 0.\n"
            "       PROCEDURE DIVISION.\n"
            "           PERFORM UNTIL WS-CHOICE = 4\n"
            "               ACCEPT WS-CHOICE\n"
            '               DISPLAY "CHOICE=" WS-CHOICE\n'
            "           END-PERFORM.\n"
            "           STOP RUN.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        t0 = time.perf_counter()
        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "atm_menu.cbl", "cobol_code": atm_cobol},
        )
        assert mig_res.status_code == 200
        java_code = mig_res.json()["data"]["java_code"]
        assert "public class AtmMenu" in java_code
        assert "_lg_" in java_code
        assert "hasNextLong" in java_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "atm_menu.cbl",
                "cobol_code": atm_cobol,
                "java_code": java_code,
            },
        )
        elapsed = time.perf_counter() - t0
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["data"]["total"] == 4
        assert "4" in t_body["data"]["test_results"][0]["input"]
        assert elapsed < 20.0
        if shutil.which("javac") and shutil.which("java"):
            assert "CHOICE=100" in t_body["data"]["test_results"][0]["java_out"]

    def test_sql_example_cbl_compiles_with_zero_javac_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx

        sql_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. SQL-EXAMPLE.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-ACCOUNT-RECORD-OLD.\n"
            "          05 WS-ACCOUNT-ID PIC 9(5) VALUE 100.\n"
            "          05 WS-ACCOUNT-FIRST-NAME PIC X(20).\n"
            "       01 WS-ACCOUNT-RECORD-NEW.\n"
            "          05 WS-ACCOUNT-ID PIC 9(5) VALUE 200.\n"
            "          05 WS-ACCOUNT-FIRST-NAME PIC X(20).\n"
            "       PROCEDURE DIVISION.\n"
            "           EXEC SQL\n"
            "               SELECT FIRST_NAME INTO :WS-ACCOUNT-FIRST-NAME\n"
            "               FROM ACCOUNTS WHERE ID = :WS-ACCOUNT-ID\n"
            "           END-EXEC.\n"
            "           IF SQLERRMC < 0\n"
            '               DISPLAY "SQL ERROR"\n'
            "           END-IF.\n"
            '           DISPLAY "SQL DONE".\n'
            "           STOP RUN.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "sql_example.cbl", "cobol_code": sql_cobol},
        )
        assert mig_res.status_code == 200
        mig_body = mig_res.json()
        assert mig_body["success"] is True
        java_code = mig_body["data"]["java_code"]
        assert "public class SqlExample" in java_code
        assert java_code.count("wsAccountId =") == 1

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "sql_example.cbl",
                "cobol_code": sql_cobol,
                "java_code": java_code,
            },
        )
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["errors"] == []
        assert t_body["data"]["total"] == 4
        if shutil.which("javac") and shutil.which("java"):
            assert t_body["success"] is True
            assert t_body["data"]["passed"] == 4

    def test_atm_interactive_loop_terminates_fast_with_loop_guard_and_menu_exit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import time
        import httpx

        atm_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. ATM-MENU.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-CHOICE PIC 9 VALUE 0.\n"
            "       PROCEDURE DIVISION.\n"
            "           PERFORM UNTIL WS-CHOICE = 4\n"
            "               ACCEPT WS-CHOICE\n"
            '               DISPLAY "CHOICE=" WS-CHOICE\n'
            "           END-PERFORM.\n"
            "           STOP RUN.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        t0 = time.perf_counter()
        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "atm_menu.cbl", "cobol_code": atm_cobol},
        )
        assert mig_res.status_code == 200
        java_code = mig_res.json()["data"]["java_code"]
        assert "public class AtmMenu" in java_code
        assert "_lg_" in java_code
        assert "hasNextLong" in java_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "atm_menu.cbl",
                "cobol_code": atm_cobol,
                "java_code": java_code,
            },
        )
        elapsed = time.perf_counter() - t0
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["data"]["total"] == 4
        assert "4" in t_body["data"]["test_results"][0]["input"]
        assert elapsed < 20.0
        if shutil.which("javac") and shutil.which("java"):
            assert "CHOICE=100" in t_body["data"]["test_results"][0]["java_out"]

    def test_main_app_cbl_no_unreachable_statement_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx

        main_app_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. MAIN-APP.\n"
            "       PROCEDURE DIVISION.\n"
            "       MAIN-PARA.\n"
            '           CALL "sub-app".\n'
            '           CANCEL "sub-app".\n'
            "           STOP RUN.\n"
            "       TRAILING-PARA.\n"
            "           DISPLAY SPACE.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "main_app.cbl", "cobol_code": main_app_cobol},
        )
        assert mig_res.status_code == 200
        mig_body = mig_res.json()
        assert mig_body["success"] is True
        java_code = mig_body["data"]["java_code"]
        assert "public class MainApp" in java_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "main_app.cbl",
                "cobol_code": main_app_cobol,
                "java_code": java_code,
            },
        )
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["errors"] == []
        assert t_body["data"]["total"] == 4
        if shutil.which("javac") and shutil.which("java"):
            assert t_body["success"] is True
            assert t_body["data"]["passed"] == 4

    def test_atm_interactive_loop_terminates_fast_with_loop_guard_and_menu_exit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import time
        import httpx

        atm_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. ATM-MENU.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-CHOICE PIC 9 VALUE 0.\n"
            "       PROCEDURE DIVISION.\n"
            "           PERFORM UNTIL WS-CHOICE = 4\n"
            "               ACCEPT WS-CHOICE\n"
            '               DISPLAY "CHOICE=" WS-CHOICE\n'
            "           END-PERFORM.\n"
            "           STOP RUN.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        t0 = time.perf_counter()
        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "atm_menu.cbl", "cobol_code": atm_cobol},
        )
        assert mig_res.status_code == 200
        java_code = mig_res.json()["data"]["java_code"]
        assert "public class AtmMenu" in java_code
        assert "_lg_" in java_code
        assert "hasNextLong" in java_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "atm_menu.cbl",
                "cobol_code": atm_cobol,
                "java_code": java_code,
            },
        )
        elapsed = time.perf_counter() - t0
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["data"]["total"] == 4
        assert "4" in t_body["data"]["test_results"][0]["input"]
        assert elapsed < 20.0
        if shutil.which("javac") and shutil.which("java"):
            assert "CHOICE=100" in t_body["data"]["test_results"][0]["java_out"]

    def test_sql_example_cbl_compiles_with_zero_javac_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx

        sql_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. SQL-EXAMPLE.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-ACCOUNT-RECORD-OLD.\n"
            "          05 WS-ACCOUNT-ID PIC 9(5) VALUE 100.\n"
            "          05 WS-ACCOUNT-FIRST-NAME PIC X(20).\n"
            "       01 WS-ACCOUNT-RECORD-NEW.\n"
            "          05 WS-ACCOUNT-ID PIC 9(5) VALUE 200.\n"
            "          05 WS-ACCOUNT-FIRST-NAME PIC X(20).\n"
            "       PROCEDURE DIVISION.\n"
            "           EXEC SQL\n"
            "               SELECT FIRST_NAME INTO :WS-ACCOUNT-FIRST-NAME\n"
            "               FROM ACCOUNTS WHERE ID = :WS-ACCOUNT-ID\n"
            "           END-EXEC.\n"
            "           IF SQLERRMC < 0\n"
            '               DISPLAY "SQL ERROR"\n'
            "           END-IF.\n"
            '           DISPLAY "SQL DONE".\n'
            "           STOP RUN.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "sql_example.cbl", "cobol_code": sql_cobol},
        )
        assert mig_res.status_code == 200
        mig_body = mig_res.json()
        assert mig_body["success"] is True
        java_code = mig_body["data"]["java_code"]
        assert "public class SqlExample" in java_code
        assert java_code.count("wsAccountId =") == 1

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "sql_example.cbl",
                "cobol_code": sql_cobol,
                "java_code": java_code,
            },
        )
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["errors"] == []
        assert t_body["data"]["total"] == 4
        if shutil.which("javac") and shutil.which("java"):
            assert t_body["success"] is True
            assert t_body["data"]["passed"] == 4

    def test_atm_interactive_loop_terminates_fast_with_loop_guard_and_menu_exit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import time
        import httpx

        atm_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. ATM-MENU.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-CHOICE PIC 9 VALUE 0.\n"
            "       PROCEDURE DIVISION.\n"
            "           PERFORM UNTIL WS-CHOICE = 4\n"
            "               ACCEPT WS-CHOICE\n"
            '               DISPLAY "CHOICE=" WS-CHOICE\n'
            "           END-PERFORM.\n"
            "           STOP RUN.\n"
        )

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.testing.router.scan_java_code",
            lambda _code: SemgrepScanResult(findings=[], warnings=[]),
        )

        def _raise_offline(self, prompt, system=None, **kwargs):
            raise httpx.ConnectError(
                "offline",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/generate"),
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_offline)
        monkeypatch.setattr("backend.agents.runtime.CLOUD_KEY_POOL.get_candidates", lambda _provider: [])

        t0 = time.perf_counter()
        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "atm_menu.cbl", "cobol_code": atm_cobol},
        )
        assert mig_res.status_code == 200
        java_code = mig_res.json()["data"]["java_code"]
        assert "public class AtmMenu" in java_code
        assert "_lg_" in java_code
        assert "hasNextLong" in java_code

        test_res = client.post(
            "/api/test",
            json={
                "file_name": "atm_menu.cbl",
                "cobol_code": atm_cobol,
                "java_code": java_code,
            },
        )
        elapsed = time.perf_counter() - t0
        assert test_res.status_code == 200
        t_body = test_res.json()
        assert t_body["data"]["total"] == 4
        assert "4" in t_body["data"]["test_results"][0]["input"]
        assert elapsed < 20.0
        if shutil.which("javac") and shutil.which("java"):
            assert "CHOICE=100" in t_body["data"]["test_results"][0]["java_out"]
