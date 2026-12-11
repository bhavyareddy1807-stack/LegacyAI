"""FastAPI router for `/api/test` returning the frozen UnifiedResponse contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.testing.cobol_runner import DEFAULT_CASES_PATH, load_test_cases
from backend.testing.equivalence_engine import run_equivalence_suite
from backend.testing.github_publisher import (
    PublishRequest,
    PublishResponse,
    publish_to_github,
)
from backend.testing.semgrep_scanner import scan_java_code

MAX_REPAIR_ATTEMPTS = 2
REPO_ROOT = Path(__file__).resolve().parents[2]

router = APIRouter(prefix="/api", tags=["testing"])

RepairCallback = Callable[[str, list[str]], str]


class TestRequest(BaseModel):
    """Request payload for `POST /api/test`."""

    repo_path: str
    file_name: str
    java_code: str


class TestCaseResult(BaseModel):
    """Single equivalence test case result."""

    case_id: str
    label: str
    input: str
    cobol_out: str
    java_out: str
    status: str
    duration_ms: float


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


def run_testing_pipeline(
    request: TestRequest,
    repair_callback: RepairCallback | None = None,
    max_attempts: int = MAX_REPAIR_ATTEMPTS,
) -> UnifiedResponse:
    """Execute equivalence tests, optional bounded repair, and Semgrep scan."""
    cobol_file, cases_file = _resolve_repo_paths(request.repo_path, request.file_name)

    if not cobol_file.is_file():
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

    if not cases_file.is_file():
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
            errors=[f"Test cases file not found: {cases_file}"],
            warnings=[],
            traceability=[],
        )

    cobol_source = cobol_file.read_text(encoding="utf-8")
    test_cases = load_test_cases(cases_file)

    current_java = request.java_code
    repair_attempts = 0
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
        suite_result = run_equivalence_suite(
            cobol_source=cobol_source,
            java_code=current_java,
            test_cases=test_cases,
            cases_path=cases_file,
        )

    scan_result = scan_java_code(current_java)
    warnings = list(scan_result.warnings)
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
    """Run equivalence verification and Semgrep scan for migrated Java code."""
    return run_testing_pipeline(request)


@router.post("/publish", response_model=PublishResponse)
def publish_migrated_java(request: PublishRequest) -> PublishResponse:
    """Publish migrated Java code and report to a GitHub branch and Pull Request."""
    return publish_to_github(request)
