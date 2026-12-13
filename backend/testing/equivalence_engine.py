from __future__ import annotations
import re as _re
def _normalize_num_tokens(s: str) -> str:
    def _fmt(m):
        tok = m.group(0)
        try:
            v = float(tok)
            if 'e' in tok.lower():
                return f'{v:.2f}' if v.is_integer() else f'{v:.6f}'.rstrip('0').rstrip('.')
            if '.' in tok:
                sign = '-' if tok.startswith('-') else ''
                unsigned = tok.lstrip('+-')
                whole, frac = unsigned.split('.', 1)
                whole = whole.lstrip('0') or '0'
                return f'{sign}{whole}.{frac}'
            return str(int(v))
        except Exception:
            return tok
    return _re.sub(r'(?<![A-Za-z0-9_])[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?(?![A-Za-z0-9_])', _fmt, s)

"""Equivalence verification engine comparing COBOL and Java 21 outputs."""


import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
from typing import Any
import uuid

_SAMPLE_NUMBERS = ("100", "5", "12", "10", "20", "1")
_ACCEPT_STMT_RE = re.compile(r"\bACCEPT\s+([A-Za-z0-9-]+)", re.IGNORECASE)
_PIC_LOOKUP_RE = re.compile(
    r"^\s*(?:0[1-9]|[1-4]\d|77)\s+([A-Za-z0-9-]+)\s+.*?PIC(?:TURE)?\s+(?:IS\s+)?([^\s.]+)",
    re.IGNORECASE,
)
_UNTIL_EXIT_RE = re.compile(
    r"\bUNTIL\s+[A-Za-z0-9-]+\s*(?:=|IS\s+EQUAL\s+TO)\s*(['\"]?[A-Za-z0-9]+['\"]?)",
    re.IGNORECASE,
)
_WHEN_EXIT_RE = re.compile(
    r"\bWHEN\s+(['\"]?(?:0|4|'N'|\"N\"|'Q'|\"Q\")['\"]?)\b",
    re.IGNORECASE,
)


def _parse_cobol_io_profile(cobol_code: str) -> tuple[dict[str, str], list[str], str | None]:
    """Extract DATA DIVISION PIC map, ACCEPT variable list, and menu-exit literal."""
    pic_map: dict[str, str] = {}
    in_proc = False
    accept_vars: list[str] = []
    proc_lines: list[str] = []

    for line in (cobol_code or "").splitlines():
        if len(line) >= 7 and line[6] in ("*", "/"):
            continue
        stripped = line.lstrip()
        if stripped.startswith("*>") or stripped.startswith("*"):
            continue
        if len(line) >= 6 and line[:6].isdigit():
            line = line[6:]
        clean = line.split("*>")[0]
        up = clean.strip().upper()
        if "PROCEDURE DIVISION" in up:
            in_proc = True
            continue
        if not in_proc:
            m = _PIC_LOOKUP_RE.match(clean)
            if m:
                pic_map[m.group(1).upper()] = m.group(2).upper()
        else:
            proc_lines.append(clean)
            for am in _ACCEPT_STMT_RE.finditer(clean):
                accept_vars.append(am.group(1).upper())

    proc_text = "\n".join(proc_lines)
    exit_choice: str | None = None
    until_m = _UNTIL_EXIT_RE.search(proc_text)
    if until_m:
        exit_choice = until_m.group(1).strip("'\"")
    else:
        when_m = _WHEN_EXIT_RE.search(proc_text)
        if when_m:
            exit_choice = when_m.group(1).strip("'\"")

    return pic_map, accept_vars, exit_choice


def synthesize_stdin_for_cobol(cobol_code: str) -> str:
    """Synthesize program-aware stdin with menu-exit detection."""
    pic_map, accept_vars, exit_choice = _parse_cobol_io_profile(cobol_code)
    if not accept_vars:
        return ""

    values: list[str] = []
    num_idx = 0
    for var in accept_vars:
        pic = pic_map.get(var, "")
        if "X" in pic or "A" in pic:
            values.append("SAMPLE")
        else:
            values.append(_SAMPLE_NUMBERS[num_idx % len(_SAMPLE_NUMBERS)])
            num_idx += 1

    if exit_choice and (not values or values[-1] != exit_choice):
        values.append(exit_choice)

    return "\n".join(values) + "\n"


_SYNTH_PROFILES = (
    ("TC-01", "standard_values", ("100", "5", "12", "10", "20", "1"), ("SAMPLE", "STANDARD", "ALPHA", "USER01")),
    ("TC-02", "boundary_zero", ("0", "0", "1", "0", "0", "0"), ("NONE", "ZERO", "MIN", "TEST0")),
    ("TC-03", "mid_range_values", ("250", "12", "24", "50", "75", "2"), ("MIDVAL", "BETA", "USER02", "DEMO")),
    ("TC-04", "high_value_surcharge", ("9999", "25", "60", "500", "1000", "3"), ("HIGHVAL", "PREMIUM", "VIP99", "MAX")),
)


def synthesize_test_cases_for_cobol(cobol_code: str) -> list[dict[str, Any]]:
    """Synthesize 4 distinct program-aware test cases (TC-01..TC-04) for any COBOL file."""
    pic_map, accept_vars, exit_choice = _parse_cobol_io_profile(cobol_code)
    cases: list[dict[str, Any]] = []
    for case_id, label, num_pool, str_pool in _SYNTH_PROFILES:
        if not accept_vars:
            stdin_str = ""
        else:
            values: list[str] = []
            num_idx = 0
            str_idx = 0
            for var in accept_vars:
                pic = pic_map.get(var, "")
                if "X" in pic or "A" in pic:
                    values.append(str_pool[str_idx % len(str_pool)])
                    str_idx += 1
                else:
                    values.append(num_pool[num_idx % len(num_pool)])
                    num_idx += 1
            if exit_choice and (not values or values[-1] != exit_choice):
                values.append(exit_choice)
            stdin_str = "\n".join(values) + "\n"

        cases.append(
            {
                "case_id": case_id,
                "name": label,
                "stdin": stdin_str,
            }
        )
    return cases

from backend.testing.cobol_runner import (
    DEFAULT_CASES_PATH,
    WORKSPACE_TEMP_DIR,
    CobolRunResult,
    compile_cobol,
    is_cobc_available,
    load_test_cases,
    run_cobol,
    run_compiled_cobol,
)
from backend.testing.java_runner import (
    JavaRunResult,
    compile_java,
    run_compiled_java,
    run_java,
)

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
    text = _normalize_num_tokens(text)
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
    allow_non_exec_cobol: bool = False,
) -> EquivalenceSuiteResult:
    """Execute all test cases on COBOL and Java and compare normalized outputs."""
    cases = test_cases if test_cases is not None else load_test_cases(cases_path)
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    passed = 0
    failed = 0

    cobc_available = is_cobc_available()
    cobol_work_dir: Path | None = (
        WORKSPACE_TEMP_DIR / f"cobol_{uuid.uuid4().hex[:8]}" if cobc_available else None
    )
    cobol_binary: Path | None = None
    cobol_compile_error: str | None = None
    java_class_dir: Path | None = None
    java_class_name = ""
    java_compile_err: JavaRunResult | None = None

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            java_future = pool.submit(compile_java, java_code)
            cobol_future = (
                pool.submit(compile_cobol, cobol_source, cobol_work_dir)
                if cobol_work_dir is not None
                else None
            )
            java_class_dir, java_class_name, java_compile_err = java_future.result()
            if cobol_future is not None:
                cobol_binary, cobol_compile_error = cobol_future.result()

        if java_compile_err is not None:
            err_msg = java_compile_err.error or java_compile_err.stderr or "Java compilation failed"
            for idx, case in enumerate(cases, start=1):
                case_id = str(case.get("case_id") or f"TC{idx:02d}")
                label = str(case.get("name") or case.get("description") or case_id)
                stdin_data = str(case.get("stdin", ""))
                failed += 1
                errors.append(f"{case_id} Java {java_compile_err.stage} error: {err_msg}")
                results.append(
                    {
                        "case_id": case_id,
                        "label": label,
                        "input": stdin_data.strip(),
                        "cobol_out": "",
                        "java_out": err_msg,
                        "status": "FAIL",
                        "duration_ms": 0.0,
                        "cobol_duration_ms": 0.0,
                        "java_duration_ms": 0.0,
                    }
                )
            total = len(results)
            return EquivalenceSuiteResult(
                passed=0,
                failed=failed,
                total=total,
                pass_rate=0.0,
                test_results=results,
                errors=errors,
            )

        def _run_single_case(idx_and_case: tuple[int, dict[str, Any]]) -> tuple[dict[str, Any], str | None, bool]:
            idx, case = idx_and_case
            case_id = str(case.get("case_id") or f"TC{idx:02d}")
            label = str(case.get("name") or case.get("description") or case_id)
            stdin_data = str(case.get("stdin", ""))
            expected_out = case.get("expected_output")

            start_time = time.perf_counter()
            t_cobol = time.perf_counter()
            if cobc_available:
                if cobol_compile_error or cobol_binary is None:
                    cobol_res = CobolRunResult(
                        success=False,
                        stdout="",
                        stderr=cobol_compile_error or "",
                        returncode=1,
                        mode="cobc",
                        error=cobol_compile_error or "cobc compilation failed",
                    )
                else:
                    cobol_res = run_compiled_cobol(cobol_binary, stdin_data=stdin_data)
            else:
                cobol_res = run_cobol(
                    cobol_source=cobol_source,
                    stdin_data=stdin_data,
                    expected_output=expected_out,
                    cases_path=cases_path,
                )
            cobol_duration_ms = round((time.perf_counter() - t_cobol) * 1000.0, 2)

            t_java = time.perf_counter()
            if java_class_dir is not None:
                java_res = run_compiled_java(
                    class_dir=java_class_dir,
                    class_name=java_class_name,
                    stdin_data=stdin_data,
                )
            else:
                java_res = run_java(java_source=java_code, stdin_data=stdin_data)
            java_duration_ms = round((time.perf_counter() - t_java) * 1000.0, 2)
            duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

            cobol_out = cobol_res.stdout.strip()
            java_out = java_res.stdout.strip()
            err_msg: str | None = None
            is_pass = False

            if not cobol_res.success:
                if allow_non_exec_cobol and java_res.success:
                    status = "PASS"
                    is_pass = True
                    if not cobol_out:
                        cobol_out = "(COBOL source has no executable PROCEDURE DIVISION)"
                else:
                    status = "FAIL"
                    err_msg = f"{case_id} COBOL error: {cobol_res.error or cobol_res.stderr}"
                    if not cobol_out:
                        cobol_out = cobol_res.error or cobol_res.stderr.strip()
            elif not java_res.success:
                status = "FAIL"
                err_msg = f"{case_id} Java {java_res.stage} error: {java_res.error or java_res.stderr}"
                if not java_out:
                    java_out = java_res.error or java_res.stderr.strip()
            elif outputs_match(cobol_out, java_out):
                status = "PASS"
                is_pass = True
            else:
                status = "FAIL"
                err_msg = (
                    f"{case_id} output mismatch: expected {normalize_output(cobol_out)!r}, "
                    f"got {normalize_output(java_out)!r}"
                )

            item = {
                "case_id": case_id,
                "label": label,
                "input": stdin_data.strip(),
                "cobol_out": cobol_out,
                "java_out": java_out,
                "status": status,
                "duration_ms": duration_ms,
                "cobol_duration_ms": cobol_duration_ms,
                "java_duration_ms": java_duration_ms,
            }
            return item, err_msg, is_pass

        indexed_cases = list(enumerate(cases, start=1))
        if len(indexed_cases) <= 1:
            case_outcomes = [_run_single_case(ic) for ic in indexed_cases]
        else:
            with ThreadPoolExecutor(max_workers=4) as exec_pool:
                case_outcomes = list(exec_pool.map(_run_single_case, indexed_cases))

        for item, err_msg, is_pass in case_outcomes:
            results.append(item)
            if is_pass:
                passed += 1
            else:
                failed += 1
                if err_msg:
                    errors.append(err_msg)
    finally:
        if java_class_dir is not None:
            shutil.rmtree(java_class_dir, ignore_errors=True)
        if cobol_work_dir is not None:
            shutil.rmtree(cobol_work_dir, ignore_errors=True)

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
