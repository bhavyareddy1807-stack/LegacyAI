"""Unit tests for backend.agents.runtime (cache, round-robin, budgets, parallel endpoint)."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.agents.runtime import (
    AGENT_BUDGETS,
    AGENT_CACHE,
    ANALYSIS_BUDGET_SEC,
    AgentCache,
    RoundRobinPool,
    TEST_BUDGET_SEC,
    run_agent_with_budget,
)
from backend.main import app
from backend.schemas import UnifiedResponse
from backend.testing.semgrep_scanner import SemgrepScanResult


class TestAgentCache:
    def test_sha256_cache_hit_and_ttl_expiry(self) -> None:
        cache = AgentCache(ttl_seconds=0.15)
        res = UnifiedResponse(
            success=True,
            stage="migration",
            status="completed",
            data={"java_code": "class Demo {}"},
        )
        payload = {"cobol_code": "DISPLAY 'HI'."}
        cache.set("migration", "qwen2.5:1.5b", payload, res)

        hit = cache.get("migration", "qwen2.5:1.5b", payload)
        assert hit is not None
        assert hit.data["java_code"] == "class Demo {}"

        # Different payload misses
        assert cache.get("migration", "qwen2.5:1.5b", {"cobol_code": "STOP RUN."}) is None

        # Wait past TTL
        time.sleep(0.2)
        assert cache.get("migration", "qwen2.5:1.5b", payload) is None


class TestRoundRobinPool:
    def test_cycles_across_comma_separated_endpoints_and_workers(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(
            "OLLAMA_ENDPOINTS",
            "http://127.0.0.1:11434, http://127.0.0.1:11435",
        )
        monkeypatch.setenv("OLLAMA_WORKERS_PER_ENDPOINT", "2")
        pool = RoundRobinPool()

        slots = [pool.next_worker() for _ in range(5)]
        assert [s.endpoint_url for s in slots] == [
            "http://127.0.0.1:11434/api/generate",
            "http://127.0.0.1:11435/api/generate",
            "http://127.0.0.1:11434/api/generate",
            "http://127.0.0.1:11435/api/generate",
            "http://127.0.0.1:11434/api/generate",
        ]
        assert [s.worker_id for s in slots] == [
            "worker-1",
            "worker-2",
            "worker-3",
            "worker-4",
            "worker-1",
        ]


class TestRealTimeBudgetAndCache:
    def test_budget_timeout_returns_clear_deadline_error(self) -> None:
        async def _slow_agent() -> UnifiedResponse:
            await asyncio.sleep(0.3)
            return UnifiedResponse(success=True, stage="review", status="completed")

        res = asyncio.run(
            run_agent_with_budget("review", _slow_agent, budget_sec=0.05)
        )
        assert res.success is False
        assert res.stage == "review"
        assert res.status == "failed"
        assert res.errors == [
            "Real-time deadline exceeded: review timed out after 0.05s"
        ]
        assert res.data["budget_sec"] == 0.05
        assert res.data["cache_hit"] is False
        assert res.data["elapsed_ms"] >= 0

    def test_run_agent_with_budget_caches_and_returns_cache_hit(self) -> None:
        cache = AgentCache(ttl_seconds=60.0)
        pool = RoundRobinPool(endpoints=["http://127.0.0.1:11434"], workers_per_endpoint=1)
        calls = {"count": 0}

        def _fast_agent() -> UnifiedResponse:
            calls["count"] += 1
            return UnifiedResponse(
                success=True,
                stage="migration",
                status="completed",
                data={"java_code": "public class A {}"},
            )

        first = asyncio.run(
            run_agent_with_budget(
                "migration",
                _fast_agent,
                budget_sec=5.0,
                cache_payload={"cobol": "X"},
                cache=cache,
                pool=pool,
            )
        )
        assert first.success is True
        assert first.data["cache_hit"] is False
        assert first.data["worker"] == "worker-1"
        assert calls["count"] == 1

        second = asyncio.run(
            run_agent_with_budget(
                "migration",
                _fast_agent,
                budget_sec=5.0,
                cache_payload={"cobol": "X"},
                cache=cache,
                pool=pool,
            )
        )
        assert second.success is True
        assert second.data["cache_hit"] is True
        assert second.data["worker"] == "cache"
        assert calls["count"] == 1


class TestRouterMetadataAndParallelEndpoint:
    def test_migrate_returns_runtime_metadata_and_cache_hit(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setattr(
            "backend.agents.runtime.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: "public class Demo { public static void main(String[] args) {} }",
        )
        client = TestClient(app)
        payload = {"file_name": "demo.cbl", "cobol_code": "PROCEDURE DIVISION.\nDISPLAY 'A'."}

        r1 = client.post("/api/migrate", json=payload)
        assert r1.status_code == 200
        d1 = r1.json()["data"]
        assert d1["cache_hit"] is False
        assert d1["budget_sec"] == 25.0
        assert isinstance(d1["elapsed_ms"], float)
        assert d1["worker"].startswith("worker-")

        r2 = client.post("/api/migrate", json=payload)
        assert r2.status_code == 200
        d2 = r2.json()["data"]
        assert d2["cache_hit"] is True
        assert d2["worker"] == "cache"

    def test_parallel_agents_endpoint_executes_concurrently(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        review_json = json.dumps({"summary": "Looks good.", "findings": []})
        monkeypatch.setattr(
            "backend.agents.runtime.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: review_json,
        )
        monkeypatch.setattr(
            "backend.agents.router.scan_java_code",
            lambda java_code: SemgrepScanResult(findings=[], warnings=[]),
        )
        client = TestClient(app)
        res = client.post(
            "/api/pipeline/parallel",
            json={
                "file_name": "loan_calculator.cbl",
                "cobol_code": "IDENTIFICATION DIVISION.\nPROGRAM-ID. LOAN-CALCULATOR.\nPROCEDURE DIVISION.\nDISPLAY 'OK'.",
                "java_code": "public class LoanCalculator { public static void main(String[] args) {} }",
            },
        )
        assert res.status_code == 200
        body = UnifiedResponse.model_validate(res.json())
        assert body.success is True
        assert body.stage == "parallel"
        assert "review" in body.data["agents"]
        assert "static_analysis" in body.data["agents"]
        assert body.data["agents"]["review"]["error"] is None
        assert body.data["agents"]["static_analysis"]["budget_sec"] == ANALYSIS_BUDGET_SEC
        assert AGENT_BUDGETS["test"] == TEST_BUDGET_SEC
        assert isinstance(body.data["total_elapsed_ms"], float)

    def test_migrate_falls_back_to_deterministic_java_on_ollama_500(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")

        def _raise_500(self, prompt, system=None, **kwargs):
            req = httpx.Request("POST", "http://127.0.0.1:11434/api/generate")
            resp = httpx.Response(500, request=req)
            raise httpx.HTTPStatusError(
                "Server error '500 Internal Server Error' for url 'http://127.0.0.1:11434/api/generate'",
                request=req,
                response=resp,
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_500)

        hello_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. HELLO.\n"
            "       PROCEDURE DIVISION.\n"
            '           DISPLAY "HELLO WORLD".\n'
            "           STOP RUN.\n"
        )
        client = TestClient(app)
        res = client.post(
            "/api/migrate",
            json={"file_name": "pasted_program.cbl", "cobol_code": hello_cobol},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        java_code = body["data"]["java_code"]
        assert "public class Hello" in java_code
        assert 'System.out.println("HELLO WORLD");' in java_code
        assert "Scanner" not in java_code

        # Verify richer COBOL constructs (WORKING-STORAGE, ACCEPT, COMPUTE, IF/ELSE, PERFORM)
        from backend.agents.runtime import _deterministic_cobol_to_java

        rich_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. PAYROLL-BONUS.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01 WS-HOURS PIC 9(3).\n"
            "       01 WS-RATE  PIC 9(4)V99 VALUE 10.00.\n"
            "       01 WS-PAY   PIC 9(7)V99 VALUE 0.\n"
            "       PROCEDURE DIVISION.\n"
            "           ACCEPT WS-HOURS.\n"
            "           IF WS-HOURS > 40\n"
            "               COMPUTE WS-PAY = WS-HOURS * WS-RATE\n"
            "           ELSE\n"
            "               MOVE 100 TO WS-PAY\n"
            "           END-IF.\n"
            "           PERFORM 2 TIMES\n"
            '               DISPLAY "PAY=" WS-PAY\n'
            "           END-PERFORM.\n"
            "           STOP RUN.\n"
        )
        rich_java = _deterministic_cobol_to_java(rich_cobol, file_name="payroll_bonus.cbl")
        assert "public class PayrollBonus" in rich_java
        assert "Scanner" in rich_java
        assert "hasNextLong" in rich_java
        assert "for (int _i = 0; _i < 2; _i++)" in rich_java

    def test_migrate_and_review_succeed_cleanly_when_ollama_connection_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx

        AGENT_CACHE.clear()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")

        def _raise_connect_error(self, prompt, system=None, **kwargs):
            req = httpx.Request("POST", "http://127.0.0.1:11434/api/generate")
            raise httpx.ConnectError(
                "[WinError 10061] No connection could be made because the target machine actively refused it",
                request=req,
            )

        monkeypatch.setattr("backend.agents.runtime.OllamaClient.generate", _raise_connect_error)

        hello_cobol = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. HELLO.\n"
            "       PROCEDURE DIVISION.\n"
            '           DISPLAY "HELLO WORLD".\n'
            "           STOP RUN.\n"
        )
        client = TestClient(app)
        mig_res = client.post(
            "/api/migrate",
            json={"file_name": "pasted_program.cbl", "cobol_code": hello_cobol},
        )
        assert mig_res.status_code == 200
        mig_body = mig_res.json()
        assert mig_body["success"] is True
        assert mig_body["warnings"] == []
        java_code = mig_body["data"]["java_code"]
        assert "public class Hello" in java_code

        rev_res = client.post(
            "/api/review",
            json={
                "file_name": "pasted_program.cbl",
                "cobol_code": hello_cobol,
                "java_code": java_code,
            },
        )
        assert rev_res.status_code == 200
        rev_body = rev_res.json()
        assert rev_body["success"] is True
        assert rev_body["status"] == "completed"
        assert rev_body["errors"] == []
        assert rev_body["warnings"] == []
        assert rev_body["data"]["passed"] is True
        assert rev_body["data"]["issues"] == []
        assert "Deterministic static review passed" in rev_body["data"]["summary"]

    def test_cloud_key_pool_rotates_on_401_429_and_falls_back_to_ollama_and_deterministic(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import httpx
        from backend.agents.runtime import CLOUD_KEY_POOL, _generate_with_failover, OllamaClient

        CLOUD_KEY_POOL.reset()
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        monkeypatch.setenv("GEMINI_API_KEYS", "your_gemini_key_1,real_key_1,real_key_2")
        monkeypatch.setenv("GROQ_API_KEYS", "your_groq_key_1,groq_key_1")

        # Placeholder keys must be ignored
        assert CLOUD_KEY_POOL._load_keys("gemini") == ["real_key_1", "real_key_2"]
        assert CLOUD_KEY_POOL._load_keys("groq") == ["groq_key_1"]

        calls: list[str] = []

        def _fake_gemini(api_key: str, prompt: str, system=None, model="gemini-2.5-flash", timeout=6.0) -> str:
            calls.append(f"gemini:{api_key}")
            if api_key == "real_key_1":
                req = httpx.Request("POST", "https://generativelanguage.googleapis.com/")
                raise httpx.HTTPStatusError("429 Too Many Requests", request=req, response=httpx.Response(429, request=req))
            return "public class Hello { public static void main(String[] args) {} }"

        monkeypatch.setattr("backend.agents.runtime._call_gemini", _fake_gemini)
        out = _generate_with_failover(OllamaClient(), prompt="test")
        assert "public class Hello" in out
        assert calls == ["gemini:real_key_1", "gemini:real_key_2"]

        # real_key_1 is now degraded; next call skips it and tries real_key_2 -> Groq -> Ollama
        calls.clear()

        def _all_fail_gemini(api_key: str, prompt: str, system=None, model="gemini-2.5-flash", timeout=6.0) -> str:
            calls.append(f"gemini:{api_key}")
            req = httpx.Request("POST", "https://generativelanguage.googleapis.com/")
            raise httpx.HTTPStatusError("401 Unauthorized", request=req, response=httpx.Response(401, request=req))

        def _all_fail_groq(api_key: str, prompt: str, system=None, model="llama-3.3-70b-versatile", timeout=6.0) -> str:
            calls.append(f"groq:{api_key}")
            req = httpx.Request("POST", "https://api.groq.com/")
            raise httpx.HTTPStatusError("429 Rate Limit", request=req, response=httpx.Response(429, request=req))

        monkeypatch.setattr("backend.agents.runtime._call_gemini", _all_fail_gemini)
        monkeypatch.setattr("backend.agents.runtime._call_groq", _all_fail_groq)
        monkeypatch.setattr(
            "backend.agents.runtime.OllamaClient.generate",
            lambda self, prompt, system=None, **kwargs: "public class OllamaFallback {}",
        )
        out2 = _generate_with_failover(OllamaClient(), prompt="test2")
        assert "OllamaFallback" in out2
        assert calls == ["gemini:real_key_2", "groq:groq_key_1"]
