"""Migration graph node converting COBOL source to Java 21 with traceability."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from backend.agents.java_sanitizer import sanitize_java_code
from backend.agents.llm_client import (
    OllamaClient,
    clean_code_output,
    is_fallback_cache_enabled,
)
from backend.agents.prompts import MIGRATION_SYSTEM_PROMPT, build_migration_prompt
from backend.agents.state import AgentState
from backend.schemas import TraceabilityItem, UnifiedResponse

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
    """Parse a COBOL line range string such as '20-28' into [start, end]."""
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
    """Look up a matching rule_summary in extracted_rules or build a clear default."""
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
    """Extract Java method name from a declaration line, ignoring control blocks."""
    stripped = line.strip()
    match = _METHOD_DECL_RE.match(stripped)
    if not match:
        return None
    name = match.group(1)
    if name in _NON_METHOD_KEYWORDS:
        return None
    return name


def _count_braces_outside_literals(line: str, in_block_comment: bool) -> tuple[int, int, bool]:
    """Count opening and closing braces on a line, ignoring strings and comments."""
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


def _find_block_span(lines: List[str], trace_idx: int) -> tuple[int, int, Optional[str]]:
    """Determine 1-based [start, end] line numbers and method name for a trace tag."""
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

    # Track enclosing method name and closing depth for blocks nested inside methods.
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

    # Support fallback cache JSON envelope when USE_FALLBACK_CACHE=true.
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


def migration_node(
    state: AgentState,
    client: Optional[OllamaClient] = None,
) -> AgentState:
    """LangGraph node wrapper around run_migration."""
    response = run_migration(
        cobol_code=state.get("cobol_code", ""),
        extracted_rules=state.get("extracted_rules", []),
        risk_warnings=state.get("risk_warnings", []),
        client=client,
    )

    updated: AgentState = dict(state)  # type: ignore[assignment]
    updated["java_code"] = str(response.data.get("java_code", ""))
    updated["traceability"] = [item.model_dump() for item in response.traceability]
    updated["status"] = response.status
    return updated
