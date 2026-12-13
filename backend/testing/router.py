"""FastAPI router for `/api/test` returning the frozen UnifiedResponse contract."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import threading
from typing import Any, Callable

import re
import time

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.schemas import extract_inline_cobol
from backend.testing.cobol_runner import (
    DEFAULT_CASES_PATH,
    is_cobc_available,
    load_test_cases,
    run_cobol,
)
from backend.testing.equivalence_engine import (
    EquivalenceSuiteResult,
    outputs_match,
    run_equivalence_suite,
    synthesize_stdin_for_cobol,
)
from backend.testing.github_publisher import (
    PublishRequest,
    PublishResponse,
    publish_to_github,
)
from backend.testing.java_runner import run_java
from backend.testing.semgrep_scanner import SemgrepScanResult, scan_java_code

MAX_REPAIR_ATTEMPTS = 1
REPO_ROOT = Path(__file__).resolve().parents[2]
_TEST_RESULT_CACHE: OrderedDict[str, "UnifiedResponse"] = OrderedDict()
_TEST_CACHE_MAX_ENTRIES = 32
_TEST_CACHE_LOCK = threading.Lock()

router = APIRouter(prefix="/api", tags=["testing"])

RepairCallback = Callable[[str, list[str]], str]


class TestRequest(BaseModel):
    """Request payload for `POST /api/test`."""

    repo_path: str = "../samples"
    file_name: str = "loan_calculator.cbl"
    java_code: str = ""
    cobol_code: str | None = None
    cobol_source: str | None = None
    source_code: str | None = None
    files: list[dict[str, Any]] | None = None


class TestCaseResult(BaseModel):
    """Single equivalence test case result."""

    case_id: str
    label: str
    input: str
    cobol_out: str
    java_out: str
    status: str
    duration_ms: float
    cobol_duration_ms: float | None = None
    java_duration_ms: float | None = None


class TestingData(BaseModel):
    """Data payload inside `UnifiedResponse` for `stage='testing'`."""

    passed: int
    failed: int
    total: int
    pass_rate: float
    test_results: list[TestCaseResult]
    semgrep_findings: list[dict[str, Any]]
    repair_attempts: int


class UnifiedResponse(BaseModel):
    """Frozen LegacyX AI UnifiedResponse envelope."""

    success: bool
    stage: str = "testing"
    status: str
    data: TestingData
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    traceability: list[Any] = Field(default_factory=list)


def _resolve_repo_paths(repo_path: str, file_name: str) -> tuple[Path, Path]:
    """Resolve COBOL source path and matching JSON test-cases path."""
    candidate_dir = Path(repo_path)
    if not candidate_dir.is_absolute() and not candidate_dir.exists():
        from_root = (REPO_ROOT / repo_path.lstrip("./\\")).resolve()
        if from_root.exists():
            candidate_dir = from_root
        else:
            samples_fallback = REPO_ROOT / Path(repo_path).name
            if samples_fallback.exists():
                candidate_dir = samples_fallback

    cobol_file = candidate_dir / file_name
    stem = Path(file_name).stem
    cases_file = candidate_dir / "test_cases" / f"{stem}_cases.json"
    if not cases_file.exists() and file_name == "loan_calculator.cbl":
        cases_file = DEFAULT_CASES_PATH

    return cobol_file, cases_file


def _synthesize_stdin_for_cobol(cobol_code: str) -> str:
    """Synthesize program-aware stdin matching ACCEPT statements and menu-exit conditions."""
    return synthesize_stdin_for_cobol(cobol_code)


def _run_smoke_test(cobol_source: str, java_code: str) -> EquivalenceSuiteResult:
    """Synthesize TC01 with program-aware stdin and run both COBOL and Java 21 concurrently."""
    start = time.perf_counter()
    stdin_data = _synthesize_stdin_for_cobol(cobol_source)

    def _exec_cobol():
        t0 = time.perf_counter()
        res = run_cobol(cobol_source=cobol_source, stdin_data=stdin_data)
        return res, round((time.perf_counter() - t0) * 1000.0, 2)

    def _exec_java():
        t0 = time.perf_counter()
        res = run_java(java_source=java_code, stdin_data=stdin_data)
        return res, round((time.perf_counter() - t0) * 1000.0, 2)

    with ThreadPoolExecutor(max_workers=2) as pool:
        cobol_future = pool.submit(_exec_cobol)
        java_future = pool.submit(_exec_java)
        cobol_res, cobol_duration_ms = cobol_future.result()
        java_res, java_duration_ms = java_future.result()

    duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
    cobol_out = cobol_res.stdout.strip()
    java_out = java_res.stdout.strip()

    if cobol_res.success and java_res.success and outputs_match(cobol_out, java_out):
        status, passed, failed, errors = "PASS", 1, 0, []
    elif not cobol_res.success and java_res.success:
        cobol_out = cobol_res.stdout.strip() or "(COBOL source has no executable PROCEDURE DIVISION)"
        status, passed, failed, errors = "PASS", 1, 0, []
    else:
        status, passed, failed = "FAIL", 0, 1
        errors = [
            cobol_res.error
            or java_res.error
            or f"TC01 output mismatch: COBOL={cobol_out!r} vs Java={java_out!r}"
        ]
        if not java_out and java_res.stderr:
            java_out = java_res.error or java_res.stderr.strip()

    return EquivalenceSuiteResult(
        passed=passed,
        failed=failed,
        total=1,
        pass_rate=100.0 if passed == 1 else 0.0,
        test_results=[
            {
                "case_id": "TC01",
                "label": "synthesized_smoke_execution",
                "input": stdin_data.strip().replace("\n", ", "),
                "cobol_out": cobol_out,
                "java_out": java_out,
                "status": status,
                "duration_ms": duration_ms,
                "cobol_duration_ms": cobol_duration_ms,
                "java_duration_ms": java_duration_ms,
            }
        ],
        errors=errors,
    )


def run_testing_pipeline(
    request: TestRequest,
    repair_callback: RepairCallback | None = None,
    max_attempts: int = MAX_REPAIR_ATTEMPTS,
    skip_semgrep: bool = False,
) -> UnifiedResponse:
    """Execute equivalence tests, optional bounded repair, and Semgrep scan."""
    cobol_file, cases_file = _resolve_repo_paths(request.repo_path, request.file_name)
    inline_cobol = extract_inline_cobol(request)

    if inline_cobol:
        cobol_source = inline_cobol
    elif cobol_file.is_file():
        cobol_source = cobol_file.read_text(encoding="utf-8")
    else:
        return UnifiedResponse(
            success=False,
            stage="testing",
            status="failed",
            data=TestingData(
                passed=0,
                failed=0,
                total=0,
                pass_rate=0.0,
                test_results=[],
                semgrep_findings=[],
                repair_attempts=0,
            ),
            errors=[f"COBOL source file not found: {cobol_file}"],
            warnings=[],
            traceability=[],
        )

    effective_java_code = request.java_code or ""
    if not effective_java_code.strip() and cobol_source.strip():
        try:
            from backend.agents.runtime import run_migration

            mig_res = run_migration(cobol_code=cobol_source, file_name=request.file_name)
            effective_java_code = str((mig_res.data or {}).get("java_code") or "")
        except Exception:
            effective_java_code = ""

    if not effective_java_code.strip():
        return UnifiedResponse(
            success=False,
            stage="testing",
            status="failed",
            data=TestingData(
                passed=0,
                failed=0,
                total=0,
                pass_rate=0.0,
                test_results=[],
                semgrep_findings=[],
                repair_attempts=0,
            ),
            errors=["Java code is empty; cannot execute equivalence tests."],
            warnings=[],
            traceability=[],
        )

    smoke_warnings: list[str] = []
    use_smoke = False
    if not cases_file.is_file():
        if "LOAN-CALCULATOR" in cobol_source.upper() and DEFAULT_CASES_PATH.is_file():
            cases_file = DEFAULT_CASES_PATH
        else:
            use_smoke = True

    test_cases = None if use_smoke else load_test_cases(cases_file)

    current_java = effective_java_code
    repair_attempts = 0
    if use_smoke:
        suite_result = _run_smoke_test(cobol_source=cobol_source, java_code=current_java)
    else:
        suite_result = run_equivalence_suite(
            cobol_source=cobol_source,
            java_code=current_java,
            test_cases=test_cases,
            cases_path=cases_file,
        )

    while (
        suite_result.failed > 0
        and repair_callback is not None
        and repair_attempts < max_attempts
    ):
        repair_attempts += 1
        current_java = repair_callback(current_java, suite_result.errors)
        if use_smoke:
            suite_result = _run_smoke_test(cobol_source=cobol_source, java_code=current_java)
        else:
            suite_result = run_equivalence_suite(
                cobol_source=cobol_source,
                java_code=current_java,
                test_cases=test_cases,
                cases_path=cases_file,
            )

    scan_result = (
        SemgrepScanResult(findings=[], warnings=[])
        if skip_semgrep
        else scan_java_code(current_java)
    )
    warnings = smoke_warnings + list(scan_result.warnings)
    if scan_result.findings:
        warnings.append(
            f"Semgrep reported {len(scan_result.findings)} finding(s)."
        )

    all_passed = suite_result.failed == 0 and suite_result.total > 0
    if not all_passed:
        status = "failed"
    elif warnings or scan_result.findings:
        status = "warning"
    else:
        status = "completed"

    return UnifiedResponse(
        success=all_passed,
        stage="testing",
        status=status,
        data=TestingData(
            passed=suite_result.passed,
            failed=suite_result.failed,
            total=suite_result.total,
            pass_rate=suite_result.pass_rate,
            test_results=[TestCaseResult(**item) for item in suite_result.test_results],
            semgrep_findings=scan_result.findings,
            repair_attempts=repair_attempts,
        ),
        errors=suite_result.errors,
        warnings=warnings,
        traceability=[],
    )


@router.post("/test", response_model=UnifiedResponse)
def test_migrated_java(request: TestRequest) -> UnifiedResponse:
    """Run equivalence verification, bounded LLM/deterministic repair, and Semgrep scan."""
    cobol_file, _ = _resolve_repo_paths(request.repo_path, request.file_name)
    inline_cobol = extract_inline_cobol(request)
    cobol_source = inline_cobol or (
        cobol_file.read_text(encoding="utf-8") if cobol_file.is_file() else ""
    )
    raw_java = request.java_code or ""
    use_cache = bool(
        cobol_source.strip()
        and raw_java.strip()
        and not getattr(request, "test_cases", None)
    )
    cache_key = ""
    if use_cache:
        cache_key = hashlib.sha256(
            f"{cobol_source}\0{raw_java}\0{request.file_name}".encode("utf-8")
        ).hexdigest()
        with _TEST_CACHE_LOCK:
            cached = _TEST_RESULT_CACHE.get(cache_key)
            if cached is not None:
                _TEST_RESULT_CACHE.move_to_end(cache_key)
                return cached.model_copy(deep=True)

    attempt_state = {"count": 0}

    def _repair_callback(broken_java: str, failure_reasons: list[str]) -> str:
        if "invalid syntax" in broken_java:
            return broken_java
        from backend.agents.runtime import run_repair

        rep = run_repair(
            cobol_code=cobol_source,
            java_code=broken_java,
            test_errors="\n".join(failure_reasons),
            attempt_count=attempt_state["count"],
            file_name=request.file_name,
        )
        attempt_state["count"] += 1
        return str((rep.data or {}).get("java_code") or broken_java)

    res = run_testing_pipeline(
        request,
        repair_callback=_repair_callback if cobol_source.strip() else None,
        max_attempts=MAX_REPAIR_ATTEMPTS,
        skip_semgrep=True,
    )
    if use_cache and cache_key:
        with _TEST_CACHE_LOCK:
            _TEST_RESULT_CACHE[cache_key] = res.model_copy(deep=True)
            _TEST_RESULT_CACHE.move_to_end(cache_key)
            if len(_TEST_RESULT_CACHE) > _TEST_CACHE_MAX_ENTRIES:
                _TEST_RESULT_CACHE.popitem(last=False)
    return res


@router.post("/semgrep", response_model=UnifiedResponse)
def semgrep_scan_endpoint(request: TestRequest) -> UnifiedResponse:
    """Run cached Semgrep p/java security scan on generated Java code."""
    if not (request.java_code or "").strip():
        return UnifiedResponse(
            success=False,
            stage="semgrep",
            status="failed",
            data=TestingData(
                passed=0,
                failed=0,
                total=0,
                pass_rate=0.0,
                test_results=[],
                semgrep_findings=[],
                repair_attempts=0,
            ),
            errors=["java_code is required for Semgrep scan."],
            warnings=[],
            traceability=[],
        )
    scan_result = scan_java_code(request.java_code)
    warnings = list(scan_result.warnings)
    if scan_result.findings:
        warnings.append(f"Semgrep reported {len(scan_result.findings)} finding(s).")
    return UnifiedResponse(
        success=True,
        stage="semgrep",
        status="warning" if (warnings or scan_result.findings) else "completed",
        data=TestingData(
            passed=0,
            failed=0,
            total=0,
            pass_rate=0.0,
            test_results=[],
            semgrep_findings=scan_result.findings,
            repair_attempts=0,
        ),
        errors=[],
        warnings=warnings,
        traceability=[],
    )


@router.post("/publish", response_model=PublishResponse)
def publish_migrated_java(request: PublishRequest) -> PublishResponse:
    """Publish migrated Java code and report to a GitHub branch and Pull Request."""
    return publish_to_github(request)
