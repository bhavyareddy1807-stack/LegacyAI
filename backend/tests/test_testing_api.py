"""End-to-end tests for backend.testing.router (`POST /api/test`) and Semgrep fallback."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.testing import router as testing_router
from backend.testing.router import TestRequest, run_testing_pipeline
from backend.testing.semgrep_scanner import SemgrepScanResult, scan_java_code
from backend.tests.test_java_runner import VALID_LOAN_JAVA


def _create_test_client() -> TestClient:
    app = FastAPI()
    app.include_router(testing_router.router)
    return TestClient(app)


def test_post_api_test_end_to_end_success(monkeypatch):
    monkeypatch.setattr(
        testing_router,
        "scan_java_code",
        lambda _code: SemgrepScanResult(findings=[], warnings=[]),
    )
    client = _create_test_client()

    response = client.post(
        "/api/test",
        json={
            "repo_path": "../samples",
            "file_name": "loan_calculator.cbl",
            "java_code": VALID_LOAN_JAVA,
        },
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["success"] is True
    assert payload["stage"] == "testing"
    assert payload["status"] == "completed"
    assert payload["errors"] == []
    assert payload["warnings"] == []
    assert payload["traceability"] == []

    data = payload["data"]
    assert data["passed"] == 4
    assert data["failed"] == 0
    assert data["total"] == 4
    assert data["pass_rate"] == 100.0
    assert data["repair_attempts"] == 0
    assert data["semgrep_findings"] == []
    assert len(data["test_results"]) == 4
    assert data["test_results"][0]["case_id"] == "TC01"
    assert data["test_results"][0]["status"] == "PASS"


def test_post_api_test_compile_failure_returns_failed(monkeypatch):
    monkeypatch.setattr(
        testing_router,
        "scan_java_code",
        lambda _code: SemgrepScanResult(findings=[], warnings=[]),
    )
    client = _create_test_client()

    response = client.post(
        "/api/test",
        json={
            "repo_path": "samples",
            "file_name": "loan_calculator.cbl",
            "java_code": "public class Broken { invalid syntax }",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is False
    assert payload["stage"] == "testing"
    assert payload["status"] == "failed"
    assert payload["data"]["passed"] == 0
    assert payload["data"]["failed"] == 4
    assert len(payload["errors"]) > 0


def test_post_api_test_missing_cobol_file():
    client = _create_test_client()
    response = client.post(
        "/api/test",
        json={
            "repo_path": "samples",
            "file_name": "nonexistent.cbl",
            "java_code": VALID_LOAN_JAVA,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is False
    assert payload["status"] == "failed"
    assert "not found" in payload["errors"][0].lower()


def test_bounded_repair_callback_succeeds_within_limit(monkeypatch):
    monkeypatch.setattr(
        testing_router,
        "scan_java_code",
        lambda _code: SemgrepScanResult(findings=[], warnings=[]),
    )
    attempts_seen: list[int] = []

    def repair_fn(_broken_code: str, _errors: list[str]) -> str:
        attempts_seen.append(1)
        return VALID_LOAN_JAVA

    res = run_testing_pipeline(
        TestRequest(
            repo_path="samples",
            file_name="loan_calculator.cbl",
            java_code="public class Broken { bad }",
        ),
        repair_callback=repair_fn,
        max_attempts=2,
    )
    assert res.success is True
    assert res.status == "completed"
    assert res.data.repair_attempts == 1
    assert res.data.passed == 4
    assert len(attempts_seen) == 1


def test_bounded_repair_callback_stops_at_max_attempts(monkeypatch):
    monkeypatch.setattr(
        testing_router,
        "scan_java_code",
        lambda _code: SemgrepScanResult(findings=[], warnings=[]),
    )

    res = run_testing_pipeline(
        TestRequest(
            repo_path="samples",
            file_name="loan_calculator.cbl",
            java_code="public class StillBroken { bad }",
        ),
        repair_callback=lambda code, _errs: code,
        max_attempts=2,
    )
    assert res.success is False
    assert res.status == "failed"
    assert res.data.repair_attempts == 2


def test_semgrep_scanner_graceful_fallback_when_missing(monkeypatch):
    monkeypatch.setattr("backend.testing.semgrep_scanner._find_semgrep", lambda: None)
    result = scan_java_code(VALID_LOAN_JAVA)
    assert result.findings == []
    assert len(result.warnings) == 1
    assert "skipping" in result.warnings[0].lower()
