"""End-to-end tests for backend.testing.router (`POST /api/test`) and Semgrep fallback."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx

from backend.testing import github_publisher
from backend.testing import router as testing_router
from backend.testing.github_publisher import PublishRequest, publish_to_github
from backend.testing.router import TestRequest, run_testing_pipeline
from backend.testing.semgrep_scanner import (
    SEMGREP_TIMEOUT_SECONDS,
    SemgrepScanResult,
    clear_semgrep_cache,
    scan_java_code,
)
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
    clear_semgrep_cache()
    monkeypatch.setenv("ENABLE_SEMGREP_CLI", "1")
    monkeypatch.setattr("backend.testing.semgrep_scanner._find_semgrep", lambda: None)
    result = scan_java_code(VALID_LOAN_JAVA)
    assert result.findings == []
    assert len(result.warnings) == 1
    assert "skipping" in result.warnings[0].lower()


def test_semgrep_scanner_flags_timeout_and_sha256_cache(monkeypatch):
    import json
    import subprocess

    clear_semgrep_cache()
    monkeypatch.setenv("ENABLE_SEMGREP_CLI", "1")
    calls = {"count": 0, "cmd": None, "timeout": None}

    monkeypatch.setattr("backend.testing.semgrep_scanner._find_semgrep", lambda: "semgrep")

    def _fake_run(cmd, **kwargs):
        calls["count"] += 1
        calls["cmd"] = cmd
        calls["timeout"] = kwargs.get("timeout")
        payload = {
            "results": [
                {
                    "check_id": "java.lang.security.audit.sample",
                    "extra": {"severity": "WARNING", "message": "Sample finding"},
                    "start": {"line": 1, "col": 1},
                }
            ]
        }
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr("backend.testing.semgrep_scanner.subprocess.run", _fake_run)

    first = scan_java_code(VALID_LOAN_JAVA)
    assert calls["count"] == 1
    assert "--config" in calls["cmd"]
    assert "p/java" in calls["cmd"]
    assert "auto" not in calls["cmd"]
    assert "--no-git-ignore" in calls["cmd"]
    assert "--metrics=off" in calls["cmd"]
    assert calls["timeout"] == 30
    assert SEMGREP_TIMEOUT_SECONDS == 30
    assert len(first.findings) == 1

    # Second call with identical Java code hits SHA-256 cache without invoking subprocess
    second = scan_java_code(VALID_LOAN_JAVA)
    assert calls["count"] == 1
    assert second.findings == first.findings

    # /api/semgrep endpoint returns cached findings cleanly
    client = _create_test_client()
    semgrep_res = client.post("/api/semgrep", json={"java_code": VALID_LOAN_JAVA})
    assert semgrep_res.status_code == 200
    assert semgrep_res.json()["stage"] == "semgrep"
    assert len(semgrep_res.json()["data"]["semgrep_findings"]) == 1


def test_publish_missing_github_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    client = _create_test_client()
    response = client.post(
        "/api/publish",
        json={
            "repo_owner": "acme",
            "repo_name": "legacy-repo",
            "branch": "migrated-java",
            "java_code": VALID_LOAN_JAVA,
            "report_markdown": "# Equivalence Report\nAll 4/4 tests passed.",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is False
    assert payload["stage"] == "publishing"
    assert payload["status"] == "failed"
    assert "GITHUB_TOKEN" in payload["errors"][0]


def test_publish_to_github_success_with_mock_transport():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path == "/repos/acme/legacy-repo":
            return httpx.Response(200, json={"default_branch": "main"})
        if request.method == "GET" and path == "/repos/acme/legacy-repo/git/ref/heads/main":
            return httpx.Response(200, json={"object": {"sha": "base123"}})
        if request.method == "POST" and path == "/repos/acme/legacy-repo/git/refs":
            return httpx.Response(201, json={"ref": "refs/heads/migrated-java"})
        if request.method == "GET" and "/contents/" in path:
            return httpx.Response(404, json={"message": "Not Found"})
        if request.method == "PUT" and "/contents/" in path:
            return httpx.Response(201, json={"commit": {"sha": "commit456"}})
        if request.method == "POST" and path == "/repos/acme/legacy-repo/pulls":
            return httpx.Response(
                201, json={"html_url": "https://github.com/acme/legacy-repo/pull/42"}
            )
        return httpx.Response(404, json={"message": f"Unexpected {request.method} {path}"})

    res = publish_to_github(
        PublishRequest(
            repo_owner="acme",
            repo_name="legacy-repo",
            branch="migrated-java",
            java_code=VALID_LOAN_JAVA,
            report_markdown="# Report\n100% pass",
        ),
        token="ghp_test_token",
        transport=httpx.MockTransport(handler),
    )
    assert res.success is True
    assert res.stage == "publishing"
    assert res.status == "completed"
    assert res.data["pr_url"] == "https://github.com/acme/legacy-repo/pull/42"
    assert res.data["files_committed"] == [
        "migrated/LoanCalculator.java",
        "migrated/MIGRATION_REPORT.md",
    ]


def test_post_api_publish_route(monkeypatch):
    monkeypatch.setattr(
        testing_router,
        "publish_to_github",
        lambda req: github_publisher.PublishResponse(
            success=True,
            stage="publishing",
            status="completed",
            data={"pr_url": "https://github.com/acme/legacy-repo/pull/99", "branch": req.branch},
        ),
    )
    client = _create_test_client()
    response = client.post(
        "/api/publish",
        json={
            "repo_owner": "acme",
            "repo_name": "legacy-repo",
            "branch": "migrated-java",
            "java_code": VALID_LOAN_JAVA,
            "report_markdown": "# Report",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["pr_url"] == "https://github.com/acme/legacy-repo/pull/99"


def test_post_api_test_inline_pasted_program_smoke_execution(monkeypatch):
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
            "file_name": "pasted_program.cbl",
            "cobol_code": "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. HELLO.\n       PROCEDURE DIVISION.\n           DISPLAY 'HELLO'.\n           STOP RUN.",
            "java_code": 'public class Hello { public static void main(String[] args) { System.out.println("HELLO"); } }',
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["status"] == "completed"
    assert payload["warnings"] == []
    assert payload["data"]["passed"] == 4
    assert payload["data"]["test_results"][0]["cobol_out"] == "HELLO"
    assert payload["data"]["test_results"][0]["java_out"] == "HELLO"
    assert payload["data"]["total"] == 4
    assert payload["data"]["test_results"][0]["status"] == "PASS"
