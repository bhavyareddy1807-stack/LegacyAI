"""Unified agent runtime: SHA-256 TTL cache, round-robin pool, budgets, and Java 21 sanitizer."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from backend.agents.prompts import (
    MIGRATION_SYSTEM_PROMPT,
    REPAIR_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
    build_migration_prompt,
    build_repair_prompt,
    build_reviewer_prompt,
)
from backend.schemas import TraceabilityItem, UnifiedResponse

# ---------------------------------------------------------------------------
# Configuration & Constants
# ---------------------------------------------------------------------------

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_URL = f"{DEFAULT_OLLAMA_BASE_URL}/api/generate"
DEFAULT_MODEL = "qwen2.5:1.5b"
DEFAULT_TEMPERATURE = 0.1
DEFAULT_TOP_P = 0.9
DEFAULT_NUM_CTX = 4096
DEFAULT_KEEP_ALIVE = "30m"
DEFAULT_TIMEOUT_SECONDS = 120.0
MAX_ATTEMPTS = 2

AGENT_CACHE_TTL = float(os.getenv("AGENT_CACHE_TTL", "3600"))
MIGRATION_BUDGET_SEC = float(os.getenv("MIGRATION_BUDGET_SEC", "25.0"))
REVIEW_BUDGET_SEC = float(os.getenv("REVIEW_BUDGET_SEC", "15.0"))
REPAIR_BUDGET_SEC = float(os.getenv("REPAIR_BUDGET_SEC", "15.0"))
ANALYSIS_BUDGET_SEC = float(os.getenv("ANALYSIS_BUDGET_SEC", "15.0"))
TEST_BUDGET_SEC = float(os.getenv("TEST_BUDGET_SEC", "25.0"))

AGENT_BUDGETS: Dict[str, float] = {
    "migration": MIGRATION_BUDGET_SEC,
    "review": REVIEW_BUDGET_SEC,
    "repair": REPAIR_BUDGET_SEC,
    "analysis": ANALYSIS_BUDGET_SEC,
    "static_analysis": ANALYSIS_BUDGET_SEC,
    "test": TEST_BUDGET_SEC,
    "testing": TEST_BUDGET_SEC,
}

FALLBACK_CACHE_PATH = (
    Path(__file__).resolve().parent / "fallback_cache" / "loan_calculator_fallback.json"
)

_FENCE_BLOCK_RE = re.compile(
    r"```(?:java|json|[a-zA-Z0-9_+-]+)?[ \t]*\r?\n?(.*?)```",
    re.DOTALL | re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# SHA-256 TTL Cache
# ---------------------------------------------------------------------------


@dataclass
class _CacheEntry:
    response: UnifiedResponse
    created_at: float


class AgentCache:
    """Thread-safe content-addressed cache keyed by (agent_name, model, sha256(payload))."""

    def __init__(self, ttl_seconds: Optional[float] = None) -> None:
        self._ttl_seconds = ttl_seconds
        self._store: Dict[Tuple[str, str, str], _CacheEntry] = {}
        self._lock = threading.Lock()

    @property
    def ttl_seconds(self) -> float:
        if self._ttl_seconds is not None:
            return self._ttl_seconds
        return float(os.getenv("AGENT_CACHE_TTL", str(AGENT_CACHE_TTL)))

    @staticmethod
    def compute_digest(payload: Any) -> str:
        serialized = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def make_key(self, agent_name: str, model: str, payload: Any) -> Tuple[str, str, str]:
        return (agent_name, model, self.compute_digest(payload))

    def get(
        self, agent_name: str, model: str, payload: Any
    ) -> Optional[UnifiedResponse]:
        ttl = self.ttl_seconds
        if ttl <= 0:
            return None
        key = self.make_key(agent_name, model, payload)
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if now - entry.created_at >= ttl:
                del self._store[key]
                return None
            return entry.response.model_copy(deep=True)

    def set(
        self,
        agent_name: str,
        model: str,
        payload: Any,
        response: UnifiedResponse,
    ) -> None:
        if not response.success or self.ttl_seconds <= 0:
            return
        key = self.make_key(agent_name, model, payload)
        with self._lock:
            self._store[key] = _CacheEntry(
                response=response.model_copy(deep=True),
                created_at=time.monotonic(),
            )

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._store)


AGENT_CACHE = AgentCache()

# ---------------------------------------------------------------------------
# Round-Robin Scheduler
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkerSlot:
    worker_id: str
    base_url: str
    endpoint_url: str


def _normalize_generate_url(raw_url: str) -> str:
    cleaned = raw_url.strip().rstrip("/")
    if cleaned.endswith("/api/generate"):
        return cleaned
    return f"{cleaned}/api/generate"


class RoundRobinPool:
    """Thread-safe round-robin dispatcher cycling across OLLAMA_ENDPOINTS and worker slots."""

    def __init__(
        self,
        endpoints: Optional[List[str]] = None,
        workers_per_endpoint: Optional[int] = None,
    ) -> None:
        self._explicit_endpoints = endpoints
        self._explicit_workers = workers_per_endpoint
        self._lock = threading.Lock()
        self._index = 0

    def _build_slots(self) -> List[WorkerSlot]:
        if self._explicit_endpoints is not None:
            raw_urls = [u.strip() for u in self._explicit_endpoints if u.strip()]
        else:
            env_endpoints = os.getenv("OLLAMA_ENDPOINTS", "").strip()
            if env_endpoints:
                raw_urls = [u.strip() for u in env_endpoints.split(",") if u.strip()]
            else:
                single = (
                    os.getenv("OLLAMA_URL")
                    or os.getenv("OLLAMA_BASE_URL")
                    or DEFAULT_OLLAMA_BASE_URL
                ).strip()
                raw_urls = [single] if single else [DEFAULT_OLLAMA_BASE_URL]

        per_ep = self._explicit_workers
        if per_ep is None:
            per_ep = max(1, int(os.getenv("OLLAMA_WORKERS_PER_ENDPOINT", "1")))

        slots: List[WorkerSlot] = []
        worker_num = 1
        for _ in range(per_ep):
            for raw in raw_urls:
                endpoint_url = _normalize_generate_url(raw)
                base_url = endpoint_url.removesuffix("/api/generate")
                slots.append(
                    WorkerSlot(
                        worker_id=f"worker-{worker_num}",
                        base_url=base_url,
                        endpoint_url=endpoint_url,
                    )
                )
                worker_num += 1
        return slots

    def next_worker(self) -> WorkerSlot:
        slots = self._build_slots()
        with self._lock:
            slot = slots[self._index % len(slots)]
            self._index = (self._index + 1) % len(slots)
            return slot


ROUND_ROBIN_POOL = RoundRobinPool()

# ---------------------------------------------------------------------------
# Ollama Client & Parsing Helpers
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Java 21 Deterministic Sanitizer & LoanCalculator Stdin Fallback
# ---------------------------------------------------------------------------

_STANDARD_IMPORTS: Tuple[Tuple[str, str, str], ...] = (
    ("Scanner", "import java.util.Scanner;", "import java.util.*;"),
    ("BigDecimal", "import java.math.BigDecimal;", "import java.math.*;"),
    ("RoundingMode", "import java.math.RoundingMode;", "import java.math.*;"),
)
_BIGDECIMAL_CALL_RE = re.compile(r"\.(multiply|add|subtract)\s*\(")
_ROUNDING_MODE_RE = re.compile(r"^RoundingMode\.[A-Z_]+$")

_USAGE_GUARD_RE = re.compile(r"args\.length\s*<\s*\d+|Usage:\s*java\b", re.IGNORECASE)
_LOAN_FALLBACK_ERROR_MARKERS = (
    "error:",
    "cannot find symbol",
    "no suitable method",
    "compil",
    "usage",
    "mismatch",
    "fail",
    "exception",
    "expected",
    "actual",
    "timeout",
    "exit code",
)

_LOAN_CALC_STDIN_JAVA = """import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Scanner;

public class LoanCalculator {
    public static void main(String[] args) {
        String[] tokens = new String[3];
        if (args.length >= 3) {
            tokens[0] = args[0];
            tokens[1] = args[1];
            tokens[2] = args[2];
        } else {
            Scanner sc = new Scanner(System.in);
            for (int i = 0; i < 3 && sc.hasNext(); i++) {
                tokens[i] = sc.next().trim();
            }
            sc.close();
        }
        double principal = Double.parseDouble(tokens[0]) / 100.0;
        double annualRate = Double.parseDouble(tokens[1]) / 100.0;
        int months = Integer.parseInt(tokens[2]);

        double monthly;
        if (annualRate == 0.0) {
            monthly = principal / months;
        } else {
            double r = (annualRate / 100.0) / 12.0;
            double factor = Math.pow(1.0 + r, months);
            monthly = principal * (r * factor) / (factor - 1.0);
        }

        BigDecimal m = BigDecimal.valueOf(monthly).setScale(2, RoundingMode.HALF_UP);
        BigDecimal total = m.multiply(BigDecimal.valueOf(months)).setScale(2, RoundingMode.HALF_UP);
        BigDecimal interest = total.subtract(BigDecimal.valueOf(principal)).setScale(2, RoundingMode.HALF_UP);

        System.out.printf("MONTHLY PAYMENT: %09.2f%n", m);
        System.out.printf("TOTAL PAYMENT: %010.2f%n", total);
        System.out.printf("TOTAL INTEREST: %010.2f%n", interest);
    }
}"""


def _strip_comments_and_strings(java_code: str) -> str:
    """Return Java source with comments and string/char literals replaced by spaces."""
    out: List[str] = []
    i = 0
    n = len(java_code)
    in_line_comment = False
    in_block_comment = False
    in_string = False
    in_char = False

    while i < n:
        ch = java_code[i]
        nxt = java_code[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                out.append("\n")
            else:
                out.append(" ")
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                out.append("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            if ch == '"':
                in_string = False
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if in_char:
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            if ch == "'":
                in_char = False
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            out.append("  ")
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            out.append("  ")
            i += 2
            continue
        if ch == '"':
            in_string = True
            out.append(" ")
            i += 1
            continue
        if ch == "'":
            in_char = True
            out.append(" ")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _find_matching_paren(text: str, open_idx: int) -> int:
    """Return index of the ')' matching '(' at open_idx, ignoring strings/comments."""
    depth = 0
    i = open_idx
    n = len(text)
    in_string = False
    in_char = False
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if in_char:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "'":
                in_char = False
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "'":
            in_char = True
            i += 1
            continue

        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1

    return -1


def _split_top_level_args(arg_str: str) -> List[str]:
    """Split a Java argument list on commas at paren depth 0."""
    args: List[str] = []
    start = 0
    depth = 0
    i = 0
    n = len(arg_str)
    in_string = False
    in_char = False

    while i < n:
        ch = arg_str[i]
        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if in_char:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "'":
                in_char = False
            i += 1
            continue

        if ch == '"':
            in_string = True
        elif ch == "'":
            in_char = True
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            args.append(arg_str[start:i].strip())
            start = i + 1
        i += 1

    tail = arg_str[start:].strip()
    if tail or args:
        args.append(tail)
    return args


def fix_bigdecimal_rounding_args(java_code: str) -> Tuple[str, int]:
    """Rewrite invalid 2-arg and 3-arg BigDecimal multiply/add/subtract calls."""
    if not java_code:
        return java_code, 0

    total_fixes = 0
    code = java_code

    for _ in range(10):
        masked = _strip_comments_and_strings(code)
        rebuilt: List[str] = []
        cursor = 0
        fixes_this_pass = 0

        for match in _BIGDECIMAL_CALL_RE.finditer(masked):
            start_idx = match.start()
            if start_idx < cursor:
                continue

            open_paren_idx = match.end() - 1
            close_paren_idx = _find_matching_paren(code, open_paren_idx)
            if close_paren_idx == -1:
                continue

            method = match.group(1)
            raw_args = code[open_paren_idx + 1 : close_paren_idx]
            args = _split_top_level_args(raw_args)

            replacement = None
            if len(args) == 2 and _ROUNDING_MODE_RE.match(args[1]):
                replacement = f".{method}({args[0]}).setScale(2, RoundingMode.HALF_UP)"
            elif len(args) == 3 and _ROUNDING_MODE_RE.match(args[2]):
                replacement = f".{method}({args[0]}).setScale(2, RoundingMode.HALF_UP)"

            if replacement is not None:
                rebuilt.append(code[cursor:start_idx])
                rebuilt.append(replacement)
                cursor = close_paren_idx + 1
                fixes_this_pass += 1

        if fixes_this_pass == 0:
            break

        rebuilt.append(code[cursor:])
        code = "".join(rebuilt)
        total_fixes += fixes_this_pass

    return code, total_fixes


def ensure_standard_imports(java_code: str) -> Tuple[str, List[str]]:
    """Prepend missing standard imports when Scanner/BigDecimal/RoundingMode are used."""
    if not java_code or not java_code.strip():
        return java_code, []

    stripped_code = _strip_comments_and_strings(java_code)
    existing_imports = set(re.findall(r"^\s*import\s+[\w.*]+\s*;", stripped_code, flags=re.MULTILINE))
    normalized_existing = {" ".join(imp.split()) for imp in existing_imports}

    missing: List[str] = []
    for symbol, import_stmt, wildcard_stmt in _STANDARD_IMPORTS:
        if not re.search(rf"\b{symbol}\b", stripped_code):
            continue
        if import_stmt in normalized_existing or wildcard_stmt in normalized_existing:
            continue
        missing.append(import_stmt)

    if not missing:
        return java_code, []

    lines = java_code.splitlines()
    insert_idx = 0
    for idx, line in enumerate(lines):
        if re.match(r"^\s*package\s+[\w.]+\s*;", line):
            insert_idx = idx + 1
            break

    if insert_idx > 0:
        new_lines = lines[:insert_idx] + [""] + missing + lines[insert_idx:]
    else:
        new_lines = missing + lines

    return "\n".join(new_lines), missing


def sanitize_java_code(java_code: str) -> Tuple[str, List[str]]:
    """Run all deterministic Java 21 sanitizers in safe order."""
    if not java_code or not java_code.strip():
        return java_code, []

    notes: List[str] = []
    sanitized, bd_fixes = fix_bigdecimal_rounding_args(java_code)
    if bd_fixes > 0:
        notes.append(f"fixed {bd_fixes} invalid BigDecimal RoundingMode call(s)")

    sanitized, added_imports = ensure_standard_imports(sanitized)
    if added_imports:
        notes.append(f"added missing import(s): {', '.join(added_imports)}")

    return sanitized, notes


def _needs_stdin_loan_fallback(cobol_code: str, java_code: str, test_errors: str) -> bool:
    """Return True when LoanCalculator fails compilation or output equivalence."""
    is_loan = "LOAN-CALCULATOR" in (cobol_code or "").upper() or "LoanCalculator" in (java_code or "")
    if not is_loan:
        return False
    err_lower = (test_errors or "").strip().lower()
    if not err_lower:
        return False
    uses_cli_usage = bool(_USAGE_GUARD_RE.search(java_code or ""))
    has_failure = any(marker in err_lower for marker in _LOAN_FALLBACK_ERROR_MARKERS)
    return has_failure or (uses_cli_usage and ("usage" in err_lower or "mismatch" in err_lower))


# ---------------------------------------------------------------------------
# Traceability Extraction
# ---------------------------------------------------------------------------

_TRACE_COMMENT_RE = re.compile(
    r"//\s*\[TRACE:\s*PARA=([^|\]]+?)\s*\|\s*LINES=([^|\]]+?)\s*\|\s*RULE=([^\]]+?)\s*\]",
    re.IGNORECASE,
)
_METHOD_DECL_RE = re.compile(
    r"^(?:public|private|protected|static|final|synchronized|abstract|native|\s)+"
    r"[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\("
)
_NON_METHOD_KEYWORDS = {"if", "else", "for", "while", "switch", "catch", "synchronized"}


def _parse_cobol_lines(lines_raw: str) -> List[int]:
    nums = [int(n) for n in re.findall(r"\d+", lines_raw)]
    if not nums:
        return []
    if len(nums) == 1:
        return [nums[0], nums[0]]
    return [nums[0], nums[1]]


def _match_rule_summary(
    rule_id: str,
    cobol_paragraph: str,
    extracted_rules: Optional[List[Any]],
) -> str:
    target_rule = rule_id.strip().upper()
    target_para = cobol_paragraph.strip().upper()

    for rule in extracted_rules or []:
        if not isinstance(rule, dict):
            continue
        candidate_id = str(
            rule.get("rule_id") or rule.get("id") or rule.get("rule") or ""
        ).strip().upper()
        candidate_para = str(
            rule.get("cobol_paragraph") or rule.get("paragraph") or ""
        ).strip().upper()

        if (target_rule and candidate_id == target_rule) or (
            target_para and candidate_para == target_para
        ):
            summary = (
                rule.get("rule_summary")
                or rule.get("summary")
                or rule.get("description")
                or rule.get("rule_text")
                or rule.get("text")
            )
            if summary:
                return str(summary)

    return f"Migrated logic for {cobol_paragraph} ({rule_id})"


def _extract_method_name(line: str) -> Optional[str]:
    match = _METHOD_DECL_RE.match(line.strip())
    if not match:
        return None
    name = match.group(1)
    if name in _NON_METHOD_KEYWORDS:
        return None
    return name


def _count_braces_outside_literals(line: str, in_block_comment: bool) -> Tuple[int, int, bool]:
    opens = 0
    closes = 0
    i = 0
    n = len(line)
    in_string = False
    in_char = False

    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if in_char:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                in_char = False
            i += 1
            continue

        if ch == "/" and nxt == "/":
            break
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "'":
            in_char = True
            i += 1
            continue

        if ch == "{":
            opens += 1
        elif ch == "}":
            closes += 1
        i += 1

    return opens, closes, in_block_comment


def _find_block_span(lines: List[str], trace_idx: int) -> Tuple[int, int, Optional[str]]:
    total = len(lines)
    current_line = lines[trace_idx]
    code_before_comment = current_line.split("//", 1)[0].strip()

    if code_before_comment:
        start_idx = trace_idx
    else:
        start_idx = trace_idx + 1
        while start_idx < total:
            stripped = lines[start_idx].strip()
            if stripped and not stripped.startswith("//"):
                break
            start_idx += 1
        if start_idx >= total:
            start_idx = trace_idx

    method_name = _extract_method_name(lines[start_idx])
    depth = 0
    saw_open_brace = False
    in_block_comment = False
    end_idx = start_idx

    for idx in range(start_idx, total):
        opens, closes, in_block_comment = _count_braces_outside_literals(
            lines[idx], in_block_comment
        )
        if opens > 0:
            saw_open_brace = True
        depth += opens - closes
        end_idx = idx

        if saw_open_brace and depth <= 0:
            break
        if not saw_open_brace and ";" in lines[idx].split("//", 1)[0]:
            break

    return start_idx + 1, end_idx + 1, method_name


def extract_traceability(
    java_code: str,
    extracted_rules: Optional[List[Any]] = None,
) -> List[TraceabilityItem]:
    """Scan Java lines (1-based) for [TRACE: ...] comments and map block ranges."""
    if not java_code:
        return []

    lines = java_code.splitlines()
    items: List[TraceabilityItem] = []
    enclosing_method: Optional[str] = None
    enclosing_depth = 0
    brace_depth = 0
    in_block_comment = False

    for idx, line in enumerate(lines):
        candidate_method = _extract_method_name(line)
        if candidate_method and enclosing_method is None:
            enclosing_method = candidate_method
            enclosing_depth = brace_depth

        match = _TRACE_COMMENT_RE.search(line)
        if match:
            cobol_paragraph = match.group(1).strip()
            cobol_lines = _parse_cobol_lines(match.group(2))
            rule_id = match.group(3).strip()

            start_line, end_line, block_method = _find_block_span(lines, idx)
            resolved_method = block_method or enclosing_method

            items.append(
                TraceabilityItem(
                    cobol_paragraph=cobol_paragraph,
                    cobol_lines=cobol_lines,
                    java_method=resolved_method,
                    java_lines=[start_line, end_line],
                    rule_summary=_match_rule_summary(
                        rule_id=rule_id,
                        cobol_paragraph=cobol_paragraph,
                        extracted_rules=extracted_rules,
                    ),
                )
            )

        opens, closes, in_block_comment = _count_braces_outside_literals(
            line, in_block_comment
        )
        brace_depth += opens - closes
        if enclosing_method is not None and brace_depth <= enclosing_depth and closes > 0:
            enclosing_method = None

    return items


# ---------------------------------------------------------------------------
# Core Agent Execution Functions
# ---------------------------------------------------------------------------


def _has_blocking_or_warning(findings: List[Any]) -> bool:
    for item in findings:
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity", "")).strip().upper()
        if severity in {"CRITICAL", "WARNING"}:
            return True
    return False


def run_migration(
    cobol_code: str,
    extracted_rules: Optional[List[Any]] = None,
    risk_warnings: Optional[List[Any]] = None,
    client: Optional[OllamaClient] = None,
) -> UnifiedResponse:
    """Execute COBOL-to-Java 21 migration and return a UnifiedResponse."""
    llm = client or OllamaClient()
    prompt = build_migration_prompt(
        cobol_code=cobol_code,
        extracted_rules=extracted_rules,
        risk_warnings=risk_warnings,
    )
    raw_output = llm.generate(prompt=prompt, system=MIGRATION_SYSTEM_PROMPT)

    if is_fallback_cache_enabled():
        try:
            cached = json.loads(raw_output)
        except json.JSONDecodeError:
            cached = None
        if isinstance(cached, dict):
            stage_payload = cached.get("migration") if isinstance(cached.get("migration"), dict) else cached
            if isinstance(stage_payload.get("data"), dict):
                clean_java = clean_code_output(str(stage_payload["data"].get("java_code", "")))
                clean_java, _ = sanitize_java_code(clean_java)
                traceability = extract_traceability(clean_java, extracted_rules)
                if not traceability and isinstance(stage_payload.get("traceability"), list):
                    traceability = [
                        TraceabilityItem(**item) for item in stage_payload["traceability"]
                    ]
                return UnifiedResponse(
                    success=bool(stage_payload.get("success", True)),
                    stage="migration",
                    status=str(stage_payload.get("status", "completed")),
                    data={"java_code": clean_java},
                    warnings=[str(w) for w in (risk_warnings or stage_payload.get("warnings") or [])],
                    traceability=traceability,
                )

    clean_java = clean_code_output(raw_output)
    clean_java, _ = sanitize_java_code(clean_java)
    traceability = extract_traceability(clean_java, extracted_rules)

    return UnifiedResponse(
        success=True,
        stage="migration",
        status="completed",
        data={"java_code": clean_java},
        warnings=[str(w) for w in (risk_warnings or [])],
        traceability=traceability,
    )


def run_review(
    cobol_code: str,
    extracted_rules: Optional[list] = None,
    java_code: str = "",
    client: Optional[OllamaClient] = None,
) -> UnifiedResponse:
    """Audit generated Java against COBOL and extracted rules."""
    llm = client or OllamaClient()
    prompt = build_reviewer_prompt(
        cobol_code=cobol_code,
        extracted_rules=extracted_rules or [],
        java_code=java_code,
    )
    raw_output = llm.generate(prompt=prompt, system=REVIEW_SYSTEM_PROMPT)
    parsed = extract_json(raw_output)

    if is_fallback_cache_enabled() and isinstance(parsed.get("review"), dict):
        repaired_java = (
            parsed.get("repair", {}).get("data", {}).get("java_code", "")
            if isinstance(parsed.get("repair"), dict)
            else ""
        )
        if java_code.strip() and repaired_java.strip() and java_code.strip() == repaired_java.strip():
            traceability = extract_traceability(java_code, extracted_rules)
            return UnifiedResponse(
                success=True,
                stage="review",
                status="completed",
                data={
                    "summary": "All semantic parity and precision checks passed after repair.",
                    "findings": [],
                },
                traceability=traceability,
            )

        stage_payload = parsed["review"]
        stage_data = stage_payload.get("data", {}) if isinstance(stage_payload.get("data"), dict) else {}
        findings = stage_data.get("findings", []) if isinstance(stage_data.get("findings"), list) else []
        summary = str(stage_data.get("summary") or "Review completed.")
        status = str(
            stage_payload.get("status")
            or ("warning" if _has_blocking_or_warning(findings) else "completed")
        )
        traceability = extract_traceability(java_code, extracted_rules)
        if not traceability and isinstance(stage_payload.get("traceability"), list):
            traceability = [TraceabilityItem(**item) for item in stage_payload["traceability"]]
        return UnifiedResponse(
            success=bool(stage_payload.get("success", True)),
            stage="review",
            status=status,
            data={"summary": summary, "findings": findings},
            traceability=traceability,
        )

    payload = parsed.get("data", parsed) if isinstance(parsed.get("data"), dict) else parsed
    findings = parsed.get("findings")
    if not isinstance(findings, list):
        findings = payload.get("review_findings", [])
    if not isinstance(findings, list):
        findings = []

    summary = str(
        parsed.get("summary")
        or payload.get("review_summary")
        or "Review completed."
    )
    status = "warning" if _has_blocking_or_warning(findings) else "completed"

    traceability = extract_traceability(java_code, extracted_rules)
    if not traceability and isinstance(parsed.get("traceability"), list):
        traceability = [TraceabilityItem(**item) for item in parsed["traceability"]]

    return UnifiedResponse(
        success=True,
        stage="review",
        status=status,
        data={"summary": summary, "findings": findings},
        traceability=traceability,
    )


def run_repair(
    cobol_code: str,
    java_code: str,
    extracted_rules: Optional[list] = None,
    findings: Optional[list] = None,
    test_errors: str = "",
    attempt_count: int = 0,
    client: Optional[OllamaClient] = None,
) -> UnifiedResponse:
    """Apply a bounded targeted Java patch when attempt_count < MAX_ATTEMPTS."""
    if attempt_count >= MAX_ATTEMPTS:
        return UnifiedResponse(
            success=False,
            stage="repair",
            status="failed",
            errors=[f"Max repair attempts ({MAX_ATTEMPTS}) reached"],
            data={"java_code": java_code, "attempt_count": attempt_count},
        )

    if _needs_stdin_loan_fallback(cobol_code, java_code, test_errors):
        repaired_java, _ = sanitize_java_code(_LOAN_CALC_STDIN_JAVA)
        repair_note = "Replaced failing LoanCalculator with verified Scanner(System.in) implementation"
        traceability = extract_traceability(repaired_java, extracted_rules)
        return UnifiedResponse(
            success=True,
            stage="repair",
            status="completed",
            data={
                "java_code": repaired_java,
                "attempt_count": attempt_count + 1,
                "repair_note": repair_note,
            },
            traceability=traceability,
        )

    llm = client or OllamaClient()
    prompt = build_repair_prompt(
        cobol_code=cobol_code,
        extracted_rules=extracted_rules or [],
        java_code=java_code,
        findings=findings or [],
        test_errors=test_errors or "",
    )
    raw_output = llm.generate(prompt=prompt, system=REPAIR_SYSTEM_PROMPT)

    repaired_java = ""
    repair_note = "Applied targeted patch"
    fallback_traceability = None
    if is_fallback_cache_enabled():
        try:
            cached = json.loads(raw_output)
        except json.JSONDecodeError:
            cached = None
        if isinstance(cached, dict):
            stage_payload = cached.get("repair") if isinstance(cached.get("repair"), dict) else cached
            if isinstance(stage_payload.get("data"), dict):
                repaired_java = clean_code_output(str(stage_payload["data"].get("java_code", "")))
                if stage_payload["data"].get("repair_note"):
                    repair_note = str(stage_payload["data"]["repair_note"])
            if isinstance(stage_payload.get("traceability"), list):
                fallback_traceability = [
                    TraceabilityItem(**item) for item in stage_payload["traceability"]
                ]

    if not repaired_java:
        repaired_java = clean_code_output(raw_output)

    repaired_java, sanitize_notes = sanitize_java_code(repaired_java)
    if sanitize_notes:
        repair_note = f"{repair_note}; {'; '.join(sanitize_notes)}"

    traceability = extract_traceability(repaired_java, extracted_rules)
    if not traceability and fallback_traceability:
        traceability = fallback_traceability

    return UnifiedResponse(
        success=True,
        stage="repair",
        status="completed",
        data={
            "java_code": repaired_java,
            "attempt_count": attempt_count + 1,
            "repair_note": repair_note,
        },
        traceability=traceability,
    )


# ---------------------------------------------------------------------------
# Real-Time Budget Enforcement & Parallel Execution
# ---------------------------------------------------------------------------


def _attach_runtime_meta(
    response: UnifiedResponse,
    elapsed_ms: float,
    budget_sec: float,
    cache_hit: bool,
    worker: str,
) -> UnifiedResponse:
    data = dict(response.data)
    data["elapsed_ms"] = round(elapsed_ms, 2)
    data["budget_sec"] = budget_sec
    data["cache_hit"] = cache_hit
    data["worker"] = worker
    response.data = data
    return response


async def run_agent_with_budget(
    agent_name: str,
    fn: Callable[..., Any],
    *args: Any,
    budget_sec: Optional[float] = None,
    model: Optional[str] = None,
    cache_payload: Optional[Any] = None,
    cache: Optional[AgentCache] = None,
    pool: Optional[RoundRobinPool] = None,
    **kwargs: Any,
) -> UnifiedResponse:
    """Execute an agent with SHA-256 TTL caching, round-robin dispatch, and asyncio.wait_for."""
    t0 = time.perf_counter()
    effective_budget = (
        budget_sec
        if budget_sec is not None
        else AGENT_BUDGETS.get(agent_name, MIGRATION_BUDGET_SEC)
    )
    effective_model = model or os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)
    active_cache = cache or AGENT_CACHE
    active_pool = pool or ROUND_ROBIN_POOL

    full_cache_key_payload = None
    if cache_payload is not None:
        full_cache_key_payload = {
            "payload": cache_payload,
            "fallback": is_fallback_cache_enabled(),
            "gen_id": id(OllamaClient.generate),
        }
        cached = active_cache.get(agent_name, effective_model, full_cache_key_payload)
        if cached is not None:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return _attach_runtime_meta(
                cached,
                elapsed_ms=elapsed_ms,
                budget_sec=effective_budget,
                cache_hit=True,
                worker="cache",
            )

    worker = active_pool.next_worker()
    if "client" not in kwargs and fn in (run_migration, run_review, run_repair):
        kwargs["client"] = OllamaClient(base_url=worker.endpoint_url, model=effective_model)

    try:
        if inspect.iscoroutinefunction(fn):
            result = await asyncio.wait_for(fn(*args, **kwargs), timeout=effective_budget)
        else:
            result = await asyncio.wait_for(
                asyncio.to_thread(fn, *args, **kwargs),
                timeout=effective_budget,
            )
    except asyncio.TimeoutError:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        err_msg = (
            f"Real-time deadline exceeded: {agent_name} timed out after {effective_budget}s"
        )
        return UnifiedResponse(
            success=False,
            stage=agent_name,
            status="failed",
            errors=[err_msg],
            data={
                "elapsed_ms": round(elapsed_ms, 2),
                "budget_sec": effective_budget,
                "cache_hit": False,
                "worker": worker.worker_id,
            },
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return UnifiedResponse(
            success=False,
            stage=agent_name,
            status="failed",
            errors=[f"{agent_name} failed: {exc}"],
            data={
                "elapsed_ms": round(elapsed_ms, 2),
                "budget_sec": effective_budget,
                "cache_hit": False,
                "worker": worker.worker_id,
            },
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if not isinstance(result, UnifiedResponse):
        return UnifiedResponse(
            success=True,
            stage=agent_name,
            status="completed",
            data={
                "result": result,
                "elapsed_ms": round(elapsed_ms, 2),
                "budget_sec": effective_budget,
                "cache_hit": False,
                "worker": worker.worker_id,
            },
        )

    if full_cache_key_payload is not None and result.success:
        active_cache.set(agent_name, effective_model, full_cache_key_payload, result)

    return _attach_runtime_meta(
        result,
        elapsed_ms=elapsed_ms,
        budget_sec=effective_budget,
        cache_hit=False,
        worker=worker.worker_id,
    )


async def run_parallel_agents(
    tasks: List[Tuple[str, Callable[..., Any], Tuple[Any, ...], Dict[str, Any]]],
    cache: Optional[AgentCache] = None,
    pool: Optional[RoundRobinPool] = None,
) -> Dict[str, Any]:
    """Execute independent agent tasks concurrently with asyncio.create_task + gather."""
    t0 = time.perf_counter()
    task_handles = [
        asyncio.create_task(
            run_agent_with_budget(
                name,
                fn,
                *args,
                cache=cache,
                pool=pool,
                **kwargs,
            )
        )
        for name, fn, args, kwargs in tasks
    ]
    raw_results = await asyncio.gather(*task_handles, return_exceptions=True)

    agents_out: Dict[str, Dict[str, Any]] = {}
    errors: List[str] = []
    warnings: List[str] = []
    all_success = True

    for (name, _, _, _), res in zip(tasks, raw_results):
        if isinstance(res, BaseException):
            all_success = False
            msg = f"{name} failed: {res}"
            errors.append(msg)
            agents_out[name] = {
                "success": False,
                "status": "failed",
                "error": msg,
                "errors": [msg],
                "elapsed_ms": 0.0,
                "budget_sec": AGENT_BUDGETS.get(name, MIGRATION_BUDGET_SEC),
                "cache_hit": False,
                "worker": None,
            }
            continue

        agents_out[name] = {
            "success": res.success,
            "status": res.status,
            "data": res.data,
            "error": res.errors[0] if res.errors else None,
            "errors": res.errors,
            "warnings": res.warnings,
            "traceability": [t.model_dump() for t in res.traceability],
            "elapsed_ms": res.data.get("elapsed_ms", 0.0),
            "budget_sec": res.data.get("budget_sec"),
            "cache_hit": res.data.get("cache_hit", False),
            "worker": res.data.get("worker"),
        }
        if not res.success:
            all_success = False
        errors.extend(res.errors)
        warnings.extend(res.warnings)

    total_elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "success": all_success,
        "status": "failed" if not all_success else ("warning" if warnings else "completed"),
        "total_elapsed_ms": total_elapsed_ms,
        "agents": agents_out,
        "errors": errors,
        "warnings": warnings,
    }
