"""Unit tests for backend.testing.equivalence_engine."""

from pathlib import Path

from backend.testing.cobol_runner import DEFAULT_CASES_PATH, load_test_cases
from backend.testing.equivalence_engine import (
    normalize_output,
    outputs_match,
    run_equivalence_suite,
)
from backend.tests.test_java_runner import VALID_LOAN_JAVA

LOAN_CBL_PATH = Path(__file__).resolve().parents[2] / "samples" / "loan_calculator.cbl"


def test_normalize_crlf_and_trailing_whitespace():
    cobol_out = "MONTHLY PAYMENT: 856.07  \r\nTOTAL PAYMENT: 10272.84\t \r\n"
    java_out = "MONTHLY PAYMENT: 856.07\nTOTAL PAYMENT: 10272.84\n"
    assert outputs_match(cobol_out, java_out) is True


def test_normalize_cobol_leading_zeros():
    cobol_out = (
        "MONTHLY PAYMENT: 000450.00\n"
        "TOTAL PAYMENT: 0010272.84\n"
        "TOTAL INTEREST: 0000000.00\n"
    )
    java_out = (
        "MONTHLY PAYMENT: 450.00\n"
        "TOTAL PAYMENT: 10272.84\n"
        "TOTAL INTEREST: 0.00\n"
    )
    assert outputs_match(cobol_out, java_out) is True
    assert normalize_output("TC01 00450.00") == "TC01 450.00"


def test_strict_fail_on_numeric_or_logic_mismatch():
    assert outputs_match("MONTHLY PAYMENT: 000450.00", "MONTHLY PAYMENT: 450.01") is False
    assert outputs_match("MONTHLY PAYMENT: 000450.00", "MONTHLY PAYMENT: 451.00") is False
    assert outputs_match("TOTAL: 100.00", "TOTAL: 1000.00") is False


def test_run_equivalence_suite_all_pass():
    cobol_source = LOAN_CBL_PATH.read_text(encoding="utf-8")
    cases = load_test_cases(DEFAULT_CASES_PATH)
    result = run_equivalence_suite(
        cobol_source=cobol_source,
        java_code=VALID_LOAN_JAVA,
        test_cases=cases,
        cases_path=DEFAULT_CASES_PATH,
    )
    assert result.total == 4
    assert result.passed == 4
    assert result.failed == 0
    assert result.pass_rate == 100.0
    assert result.errors == []
    for item in result.test_results:
        assert item["status"] == "PASS"
        assert item["duration_ms"] >= 0


def test_run_equivalence_suite_detects_logic_bug():
    cobol_source = LOAN_CBL_PATH.read_text(encoding="utf-8")
    buggy_java = VALID_LOAN_JAVA.replace("856.07", "999.99").replace(
        'm.toPlainString()', '"999.99"'
    )
    cases = load_test_cases(DEFAULT_CASES_PATH)
    result = run_equivalence_suite(
        cobol_source=cobol_source,
        java_code=buggy_java,
        test_cases=cases,
        cases_path=DEFAULT_CASES_PATH,
    )
    assert result.total == 4
    assert result.passed == 0
    assert result.failed == 4
    assert result.pass_rate == 0.0
    assert all(item["status"] == "FAIL" for item in result.test_results)
