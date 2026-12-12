"""Local Ollama LLM client, output sanitizers, and fallback cache loader."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_URL = f"{DEFAULT_OLLAMA_BASE_URL}/api/generate"
DEFAULT_MODEL = "qwen2.5-coder:3b"
DEFAULT_TEMPERATURE = 0.1
DEFAULT_TOP_P = 0.9
DEFAULT_NUM_CTX = 4096
DEFAULT_KEEP_ALIVE = "30m"
DEFAULT_TIMEOUT_SECONDS = 120.0

FALLBACK_CACHE_PATH = (
    Path(__file__).resolve().parent / "fallback_cache" / "loan_calculator_fallback.json"
)

_FENCE_BLOCK_RE = re.compile(
    r"```(?:java|json|[a-zA-Z0-9_+-]+)?[ \t]*\r?\n?(.*?)```",
    re.DOTALL | re.IGNORECASE,
)


def _resolve_ollama_url(base_url: Optional[str] = None) -> str:
    """Build the full /api/generate URL from OLLAMA_URL or OLLAMA_BASE_URL."""
    raw = (
        base_url
        or os.getenv("OLLAMA_URL")
        or os.getenv("OLLAMA_BASE_URL")
        or DEFAULT_OLLAMA_BASE_URL
    ).strip().rstrip("/")
    if raw.endswith("/api/generate"):
        return raw
    return f"{raw}/api/generate"


def is_fallback_cache_enabled() -> bool:
    """Return True when USE_FALLBACK_CACHE env var enables cached responses."""
    return os.getenv("USE_FALLBACK_CACHE", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def load_fallback_cache(cache_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load the sample UnifiedResponse JSON fallback cache from disk."""
    target = cache_path or FALLBACK_CACHE_PATH
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in fallback cache: {target}")
    return data


def clean_code_output(raw_text: str) -> str:
    """Strip markdown fences and surrounding conversational text from Java output."""
    if not raw_text:
        return ""

    text = raw_text.strip()

    if text.startswith("```"):
        text = re.sub(
            r"^```(?:java|json|[a-zA-Z0-9_+-]+)?[ \t]*\r?\n?",
            "",
            text,
            count=1,
            flags=re.IGNORECASE,
        )
        text = re.sub(r"\r?\n?```\s*$", "", text, count=1)
        text = text.strip()
    else:
        match = _FENCE_BLOCK_RE.search(text)
        if match:
            text = match.group(1).strip()

    if "class " in text and "}" in text and not text.lstrip().startswith("{"):
        start_match = re.search(
            r"^[ \t]*(?:import\s+|public\s+class\s+|class\s+)",
            text,
            flags=re.MULTILINE,
        )
        if start_match and start_match.start() > 0:
            text = text[start_match.start() :]
        last_brace = text.rfind("}")
        if last_brace != -1:
            text = text[: last_brace + 1]

    return text.strip()


def extract_json(raw_text: str) -> dict:
    """Strip markdown fences and parse valid JSON into a dictionary safely."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Cannot extract JSON from empty response.")

    cleaned = clean_code_output(raw_text)

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as first_err:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError(f"Invalid JSON in LLM output: {first_err}") from first_err
        candidate = cleaned[start : end + 1]
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as second_err:
            raise ValueError(f"Invalid JSON in LLM output: {second_err}") from second_err

    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object, got {type(parsed).__name__}.")

    return parsed


class OllamaClient:
    """HTTP client for local Ollama /api/generate with fallback cache support."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = DEFAULT_TEMPERATURE,
        top_p: float = DEFAULT_TOP_P,
        num_ctx: int = DEFAULT_NUM_CTX,
        keep_alive: str = DEFAULT_KEEP_ALIVE,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        fallback_cache_path: Optional[Path] = None,
    ) -> None:
        self.base_url = _resolve_ollama_url(base_url)
        self.model = model or os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)
        self.temperature = temperature
        self.top_p = top_p
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.timeout = timeout
        self.fallback_cache_path = fallback_cache_path or FALLBACK_CACHE_PATH

    def get_fallback_response(self, stage: Optional[str] = None) -> Dict[str, Any]:
        """Return the cached UnifiedResponse dictionary (optionally scoped to a stage)."""
        cache = load_fallback_cache(self.fallback_cache_path)
        if stage and isinstance(cache.get(stage), dict):
            return cache[stage]
        return cache

    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        stage: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        num_ctx: Optional[int] = None,
        keep_alive: Optional[str] = None,
    ) -> str:
        """Generate text from local Ollama or return cached output if enabled."""
        if is_fallback_cache_enabled():
            return json.dumps(self.get_fallback_response(stage=stage))

        payload: Dict[str, Any] = {
            "model": model or self.model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": self.keep_alive if keep_alive is None else keep_alive,
            "options": {
                "temperature": self.temperature if temperature is None else temperature,
                "top_p": self.top_p if top_p is None else top_p,
                "num_ctx": self.num_ctx if num_ctx is None else num_ctx,
            },
        }
        if system:
            payload["system"] = system

        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(self.base_url, json=payload)
            response.raise_for_status()
            body = response.json()

        return str(body.get("response", ""))

    def generate_json(
        self,
        prompt: str,
        system: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> dict:
        """Generate a response and parse it as a JSON object."""
        raw = self.generate(prompt=prompt, system=system, stage=stage)
        return extract_json(raw)
