"""Unit tests for backend.agents.llm_client without requiring live Ollama."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

# Ensure workspace root is on sys.path when pytest is invoked from backend/ or root.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.agents.llm_client import (
    DEFAULT_KEEP_ALIVE,
    DEFAULT_MODEL,
    DEFAULT_NUM_CTX,
    DEFAULT_OLLAMA_URL,
    DEFAULT_TEMPERATURE,
    DEFAULT_TOP_P,
    OllamaClient,
    clean_code_output,
    extract_json,
    is_fallback_cache_enabled,
)


class TestCleanCodeOutput:
    """Tests for clean_code_output markdown fence stripping."""

    def test_strips_java_fence(self) -> None:
        raw = "```java\npublic class LoanCalculator {\n}\n```"
        assert clean_code_output(raw) == "public class LoanCalculator {\n}"

    def test_strips_json_fence(self) -> None:
        raw = '```json\n{"status": "ok"}\n```'
        assert clean_code_output(raw) == '{"status": "ok"}'

    def test_strips_plain_fence(self) -> None:
        raw = "```\nint x = 42;\n```"
        assert clean_code_output(raw) == "int x = 42;"

    def test_extracts_fenced_block_from_surrounding_prose(self) -> None:
        raw = "Here is the migrated class:\n```java\nclass A {}\n```\nDone."
        assert clean_code_output(raw) == "class A {}"

    def test_handles_unfenced_and_empty_text(self) -> None:
        assert clean_code_output("  public class Plain {}  ") == "public class Plain {}"
        assert clean_code_output("") == ""

    def test_trims_leading_and_trailing_explanation_around_java_code(self) -> None:
        raw = (
            "Sure! Here is the converted Java 21 code:\n"
            "import java.math.BigDecimal;\n"
            "public class LoanCalculator {\n"
            "    public static void main(String[] args) {}\n"
            "}\n"
            "Let me know if you want any changes!"
        )
        expected = (
            "import java.math.BigDecimal;\n"
            "public class LoanCalculator {\n"
            "    public static void main(String[] args) {}\n"
            "}"
        )
        assert clean_code_output(raw) == expected


class TestExtractJson:
    """Tests for extract_json safe parsing."""

    def test_parses_json_with_json_fence(self) -> None:
        raw = '```json\n{"java_code": "class Demo {}", "traceability": []}\n```'
        assert extract_json(raw) == {"java_code": "class Demo {}", "traceability": []}

    def test_parses_json_with_generic_fence(self) -> None:
        raw = '```\n{"review_summary": "clean", "review_findings": []}\n```'
        assert extract_json(raw) == {"review_summary": "clean", "review_findings": []}

    def test_parses_json_surrounded_by_prose(self) -> None:
        raw = 'Output follows:\n{"ok": true, "count": 2}\nEnd of response.'
        assert extract_json(raw) == {"ok": True, "count": 2}

    def test_raises_on_empty_invalid_or_non_dict_json(self) -> None:
        with pytest.raises(ValueError):
            extract_json("")
        with pytest.raises(ValueError):
            extract_json("not json at all")
        with pytest.raises(ValueError):
            extract_json('```json\n["not", "a", "dict"]\n```')


class TestFallbackCacheAndOllamaClient:
    """Tests for USE_FALLBACK_CACHE=true and Ollama request parameters."""

    def test_fallback_cache_env_flag(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("USE_FALLBACK_CACHE", raising=False)
        assert is_fallback_cache_enabled() is False

        monkeypatch.setenv("USE_FALLBACK_CACHE", "true")
        assert is_fallback_cache_enabled() is True

        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        assert is_fallback_cache_enabled() is False

    def test_generate_uses_fallback_cache_without_calling_ollama(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "true")

        def _forbid_network(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("httpx.Client should not be called in fallback mode")

        monkeypatch.setattr("backend.agents.llm_client.httpx.Client", _forbid_network)

        client = OllamaClient()
        raw = client.generate(prompt="migrate loan_calculator.cbl")
        parsed = json.loads(raw)

        assert parsed["success"] is True
        assert parsed["stage"] == "migration"
        assert parsed["status"] == "completed"
        assert "LoanCalculator" in parsed["data"]["java_code"]
        assert parsed["traceability"][0]["cobol_paragraph"] == "CALC-RATE"
        assert client.generate_json(prompt="migrate") == parsed

    def test_generate_sends_expected_ollama_payload(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("USE_FALLBACK_CACHE", "false")
        captured: Dict[str, Any] = {}

        class _FakeResponse:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> Dict[str, Any]:
                return {"response": '```json\n{"ok": true}\n```'}

        class _FakeClient:
            def __init__(self, timeout: float) -> None:
                captured["timeout"] = timeout

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *args: Any) -> None:
                return None

            def post(self, url: str, json: Dict[str, Any]) -> _FakeResponse:
                captured["url"] = url
                captured["payload"] = json
                return _FakeResponse()

        monkeypatch.setattr("backend.agents.llm_client.httpx.Client", _FakeClient)

        client = OllamaClient()
        result = client.generate_json(prompt="Translate COBOL", system="System msg")

        assert result == {"ok": True}
        assert captured["url"] == DEFAULT_OLLAMA_URL
        assert captured["payload"] == {
            "model": DEFAULT_MODEL,
            "prompt": "Translate COBOL",
            "system": "System msg",
            "stream": False,
            "keep_alive": DEFAULT_KEEP_ALIVE,
            "options": {
                "temperature": DEFAULT_TEMPERATURE,
                "top_p": DEFAULT_TOP_P,
                "num_ctx": DEFAULT_NUM_CTX,
            },
        }
