"""Unit tests for backend.testing.cobol_runner."""

from pathlib import Path

from backend.testing.cobol_runner import (
    DEFAULT_CASES_PATH,
    load_test_cases,
    run_cobol,
)

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
LOAN_CBL_PATH = SAMPLES_DIR / "loan_calculator.cbl"


def test_load_loan_calculator_cases():
    cases = load_test_cases(DEFAULT_CASES_PATH)
    assert len(cases) == 4
    assert cases[0]["case_id"] == "TC01"
    assert "expected_output" in cases[0]


def test_run_cobol_all_loan_cases():
    cobol_source = LOAN_CBL_PATH.read_text(encoding="utf-8")
    cases = load_test_cases(DEFAULT_CASES_PATH)

    for case in cases:
        result = run_cobol(
            cobol_source=cobol_source,
            stdin_data=case["stdin"],
            expected_output=case["expected_output"],
        )
        assert result.success is True, f"{case['case_id']} failed: {result.error}"
        assert result.returncode == 0
        assert result.stdout.strip() == case["expected_output"].strip()


def test_run_cobol_fallback_resolves_from_json():
    cobol_source = LOAN_CBL_PATH.read_text(encoding="utf-8")
    cases = load_test_cases(DEFAULT_CASES_PATH)
    first = cases[0]

    result = run_cobol(
        cobol_source=cobol_source,
        stdin_data=first["stdin"],
        force_fallback=True,
    )
    assert result.success is True
    assert result.mode == "fallback"
    assert result.stdout == first["expected_output"]


def test_run_cobol_fallback_missing_expected_output_fails():
    result = run_cobol(
        cobol_source="IDENTIFICATION DIVISION.",
        stdin_data="UNKNOWN_INPUT\n",
        force_fallback=True,
    )
    assert result.success is False
    assert result.mode == "fallback"
    assert result.returncode == 1
    assert result.error is not None
