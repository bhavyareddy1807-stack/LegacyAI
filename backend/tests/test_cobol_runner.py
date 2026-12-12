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


def test_run_cobol_in_memory_executes_arbitrary_cobol_programs():
    hello_src = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. HELLO.\n"
        "       PROCEDURE DIVISION.\n"
        '           DISPLAY "HELLO WORLD".\n'
        "           STOP RUN.\n"
    )
    hello_res = run_cobol(cobol_source=hello_src, stdin_data="", force_fallback=True)
    assert hello_res.success is True
    assert hello_res.mode == "in_memory"
    assert hello_res.returncode == 0
    assert hello_res.stdout.strip() == "HELLO WORLD"

    add_src = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. ADDITION.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-A PIC 9(5).\n"
        "       01 WS-B PIC 9(5).\n"
        "       01 WS-SUM PIC 9(6).\n"
        "       PROCEDURE DIVISION.\n"
        "           ACCEPT WS-A.\n"
        "           ACCEPT WS-B.\n"
        "           COMPUTE WS-SUM = WS-A + WS-B.\n"
        '           DISPLAY "SUM=" WS-SUM.\n'
        "           STOP RUN.\n"
    )
    add_res = run_cobol(cobol_source=add_src, stdin_data="100\n5\n", force_fallback=True)
    assert add_res.success is True
    assert add_res.mode == "in_memory"
    assert add_res.stdout.strip() == "SUM=105"
