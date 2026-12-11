"""COBOL migration risk radar for LegacyX AI.

Analyzes parsed COBOL structures (from ``cobol_parser.py``), optional
dependency graphs (from ``dependency_graph.py``), and raw COBOL source lines
to identify high-, medium-, and low-risk migration constructs with exact
1-based source line numbers, explanations, and Java migration guidance.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.analysis.cobol_parser import (
    _strip_sequence_and_comments,
    parse_cobol_file,
    parse_cobol_source,
)


COMP3_PATTERN = re.compile(
    r"\b(?:COMP-3|COMPUTATIONAL-3|PACKED-DECIMAL)\b", re.IGNORECASE
)
REDEFINES_PATTERN = re.compile(
    r"\b([A-Z0-9-]+)\s+REDEFINES\s+([A-Z0-9-]+)\b", re.IGNORECASE
)
GOTO_PATTERN = re.compile(
    r"\bGO\s*TO(?:\s+([A-Z0-9-]+))?\b", re.IGNORECASE
)
OCCURS_DEPENDING_PATTERN = re.compile(
    r"\bOCCURS\s+(?:\d+\s+TO\s+)?\d+\s+TIMES\s+DEPENDING\s+ON\s+([A-Z0-9-]+)\b|\bOCCURS\b.*\bDEPENDING\s+ON\b",
    re.IGNORECASE,
)
ON_SIZE_ERROR_PATTERN = re.compile(
    r"\b(?:NOT\s+)?ON\s+SIZE\s+ERROR\b", re.IGNORECASE
)
EXEC_BLOCK_PATTERN = re.compile(
    r"\bEXEC\s+(SQL|CICS|DLI)\b", re.IGNORECASE
)
ALTER_PATTERN = re.compile(r"^\s*ALTER\b", re.IGNORECASE)
COPY_PATTERN = re.compile(r"^\s*COPY\s+([A-Z0-9-]+)", re.IGNORECASE)


def _safe_int(value: Any, default: int = 0) -> int:
    """Convert a line number to int safely."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _make_finding(
    risk_id: str,
    risk_type: str,
    risk_level: str,
    line: int,
    explanation: str,
    migration_consideration: str,
    construct: str = "",
    paragraph: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a standardized, JSON-serializable risk finding dictionary."""
    return {
        "risk_id": risk_id,
        "risk_type": risk_type,
        "risk_level": risk_level,
        "line": line,
        "cobol_lines": [line] if line > 0 else [],
        "paragraph": paragraph,
        "construct": construct,
        "explanation": explanation,
        "migration_consideration": migration_consideration,
    }


def _scan_source_lines(
    source: str,
    add_finding: Any,
    warnings: List[str],
) -> None:
    """Scan raw COBOL source lines for constructs not fully retained in AST."""
    for line_num, raw_line in enumerate(source.splitlines(), start=1):
        try:
            cleaned, _ = _strip_sequence_and_comments(raw_line)
            if not cleaned:
                continue

            redef_match = REDEFINES_PATTERN.search(cleaned)
            if redef_match:
                alias_name = redef_match.group(1).upper()
                target_name = redef_match.group(2).upper()
                add_finding(
                    risk_type="REDEFINES",
                    risk_level="high",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        f"Data item '{alias_name}' uses REDEFINES to overlay the "
                        f"memory layout of '{target_name}'."
                    ),
                    migration_consideration=(
                        "Java does not support shared memory overlays. Model this "
                        "with explicit conversion methods, a union-like wrapper "
                        "class, or separate typed fields."
                    ),
                )

            if OCCURS_DEPENDING_PATTERN.search(cleaned):
                add_finding(
                    risk_type="OCCURS_DEPENDING_ON",
                    risk_level="medium",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        "Variable-length table declared with OCCURS DEPENDING ON."
                    ),
                    migration_consideration=(
                        "Map to a dynamically sized Java List<T> or bounded array "
                        "with explicit runtime length validation."
                    ),
                )

            if COMP3_PATTERN.search(cleaned):
                add_finding(
                    risk_type="COMP_3_PACKED_DECIMAL",
                    risk_level="medium",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        "COMP-3 / PACKED-DECIMAL field stores numeric digits in "
                        "packed binary-coded decimal format."
                    ),
                    migration_consideration=(
                        "Use Java BigDecimal for arithmetic precision and handle "
                        "packed-decimal byte encoding/decoding if interfacing with "
                        "mainframe flat files."
                    ),
                )

            if GOTO_PATTERN.search(cleaned):
                add_finding(
                    risk_type="GOTO",
                    risk_level="high",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        "Unconditional GO TO jump creates unstructured control flow."
                    ),
                    migration_consideration=(
                        "Refactor GO TO jumps into structured loops, early returns, "
                        "or dedicated helper methods in Java."
                    ),
                )

            if ON_SIZE_ERROR_PATTERN.search(cleaned):
                add_finding(
                    risk_type="ON_SIZE_ERROR",
                    risk_level="medium",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        "Arithmetic statement relies on ON SIZE ERROR overflow or "
                        "truncation handling."
                    ),
                    migration_consideration=(
                        "Implement explicit range checks, Math.addExact/multiplyExact, "
                        "or BigDecimal precision guards in Java."
                    ),
                )

            exec_match = EXEC_BLOCK_PATTERN.search(cleaned)
            if exec_match:
                exec_kind = exec_match.group(1).upper()
                add_finding(
                    risk_type=f"EXEC_{exec_kind}",
                    risk_level="high",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        f"Embedded EXEC {exec_kind} block requires external "
                        "middleware or database integration."
                    ),
                    migration_consideration=(
                        f"Replace EXEC {exec_kind} calls with JDBC/JPA repositories "
                        "or REST/service client adapters."
                    ),
                )

            if ALTER_PATTERN.match(cleaned):
                add_finding(
                    risk_type="ALTER",
                    risk_level="high",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        "ALTER statement dynamically modifies GO TO jump targets at runtime."
                    ),
                    migration_consideration=(
                        "Eliminate self-modifying control flow and replace with "
                        "explicit state variables or Strategy pattern dispatch."
                    ),
                )

            copy_match = COPY_PATTERN.match(cleaned)
            if copy_match:
                copybook = copy_match.group(1).upper()
                add_finding(
                    risk_type="COPYBOOK_INCLUDE",
                    risk_level="low",
                    line=line_num,
                    construct=cleaned,
                    explanation=(
                        f"Program includes external copybook '{copybook}'."
                    ),
                    migration_consideration=(
                        f"Resolve copybook '{copybook}' and map shared record "
                        "layouts to reusable Java DTOs."
                    ),
                )
        except Exception as exc:  # pragma: no cover - defensive guard
            warnings.append(
                f"Line {line_num}: Error scanning line in risk radar ({exc})."
            )


def analyze_risks(
    parsed_cobol: Dict[str, Any],
    dependency_graph: Optional[Dict[str, Any]] = None,
    source: Optional[str] = None,
) -> Dict[str, Any]:
    """Identify migration risks from parsed COBOL output and optional source/graph.

    Args:
        parsed_cobol: Dictionary returned by ``parse_cobol_file`` or
            ``parse_cobol_source``.
        dependency_graph: Optional dictionary returned by
            ``build_dependency_graph``.
        source: Optional raw COBOL source string (if not already on disk).

    Returns:
        JSON-serializable dictionary containing ``findings``, ``summary``,
        ``overall_risk``, ``total_findings``, ``warnings``, and ``errors``.
    """
    if not isinstance(parsed_cobol, dict):
        return {
            "success": False,
            "file_path": None,
            "file_name": None,
            "program_id": None,
            "overall_risk": "none",
            "total_findings": 0,
            "summary": {"high": 0, "medium": 0, "low": 0},
            "findings": [],
            "warnings": [],
            "errors": ["Invalid parser output: expected a dictionary."],
        }

    file_path = parsed_cobol.get("file_path")
    file_name = parsed_cobol.get("file_name")
    program_id = parsed_cobol.get("program_id")
    warnings: List[str] = list(parsed_cobol.get("warnings") or [])

    if parsed_cobol.get("success") is False:
        return {
            "success": False,
            "file_path": file_path,
            "file_name": file_name,
            "program_id": program_id,
            "overall_risk": "none",
            "total_findings": 0,
            "summary": {"high": 0, "medium": 0, "low": 0},
            "findings": [],
            "warnings": warnings,
            "errors": list(parsed_cobol.get("errors") or ["COBOL parsing failed."]),
        }

    raw_findings: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, int]] = set()

    def add_finding(
        risk_type: str,
        risk_level: str,
        line: int,
        explanation: str,
        migration_consideration: str,
        construct: str = "",
        paragraph: Optional[str] = None,
    ) -> None:
        key = (risk_type, line)
        if key in seen_keys:
            return
        seen_keys.add(key)
        raw_findings.append(
            _make_finding(
                risk_id="",
                risk_type=risk_type,
                risk_level=risk_level,
                line=line,
                explanation=explanation,
                migration_consideration=migration_consideration,
                construct=construct,
                paragraph=paragraph,
            )
        )

    # 1. Inspect DATA DIVISION variables from parser output
    variables = parsed_cobol.get("variables")
    if isinstance(variables, list):
        for var in variables:
            if not isinstance(var, dict):
                continue
            usage = str(var.get("usage") or "").upper()
            name = str(var.get("name") or "<UNKNOWN>")
            pic = str(var.get("pic") or "")
            line_num = _safe_int(var.get("line"), 0)

            if usage in {"COMP-3", "COMPUTATIONAL-3", "PACKED-DECIMAL"}:
                add_finding(
                    risk_type="COMP_3_PACKED_DECIMAL",
                    risk_level="medium",
                    line=line_num,
                    construct=f"{name} PIC {pic} {usage}".strip(),
                    explanation=(
                        f"Field '{name}' uses {usage} packed decimal representation."
                    ),
                    migration_consideration=(
                        "Use Java BigDecimal for exact decimal arithmetic and "
                        "handle packed-decimal decoding if reading binary records."
                    ),
                )

    # 2. Inspect PROCEDURE DIVISION statements from parser output
    statements = parsed_cobol.get("statements")
    if isinstance(statements, list):
        for stmt in statements:
            if not isinstance(stmt, dict):
                continue
            stmt_type = str(stmt.get("type") or "").upper()
            raw = str(stmt.get("raw") or "")
            paragraph = stmt.get("paragraph")
            line_num = _safe_int(stmt.get("start_line") or stmt.get("line"), 0)

            if stmt_type == "GO" or GOTO_PATTERN.search(raw):
                add_finding(
                    risk_type="GOTO",
                    risk_level="high",
                    line=line_num,
                    construct=raw,
                    paragraph=paragraph,
                    explanation=(
                        "GO TO statement introduces unstructured control flow."
                    ),
                    migration_consideration=(
                        "Refactor GO TO jumps into structured loops, conditional "
                        "branches, or separate Java methods."
                    ),
                )

            if ON_SIZE_ERROR_PATTERN.search(raw):
                add_finding(
                    risk_type="ON_SIZE_ERROR",
                    risk_level="medium",
                    line=line_num,
                    construct=raw,
                    paragraph=paragraph,
                    explanation=(
                        "Arithmetic operation uses ON SIZE ERROR overflow handling."
                    ),
                    migration_consideration=(
                        "Add explicit overflow checks or BigDecimal scale/precision "
                        "guards when translating to Java."
                    ),
                )

            if stmt_type == "UNSUPPORTED":
                msg = (
                    f"Line {line_num}: Unsupported COBOL construct '{raw}' "
                    "flagged by risk radar."
                )
                if msg not in warnings:
                    warnings.append(msg)
                add_finding(
                    risk_type="UNSUPPORTED_SYNTAX",
                    risk_level="high",
                    line=line_num,
                    construct=raw,
                    paragraph=paragraph,
                    explanation=(
                        f"Unsupported COBOL statement '{raw}' cannot be "
                        "automatically translated."
                    ),
                    migration_consideration=(
                        "Review this statement manually and implement equivalent "
                        "Java logic or extend the parser."
                    ),
                )

    # 3. Scan raw source if provided or readable from disk
    source_text = source
    if source_text is None and isinstance(file_path, str) and file_path not in {"", "<memory>"}:
        candidate = Path(file_path)
        if candidate.is_file():
            try:
                source_text = candidate.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                warnings.append(f"Could not read source file '{file_path}': {exc}")

    if isinstance(source_text, str) and source_text.strip():
        _scan_source_lines(source_text, add_finding, warnings)

    # 4. Incorporate dependency graph findings if provided
    if isinstance(dependency_graph, dict):
        unresolved = dependency_graph.get("unresolved_calls") or []
        for call in unresolved:
            if not isinstance(call, dict):
                continue
            line_num = _safe_int(call.get("line"), 0)
            target = call.get("target") or "<UNKNOWN>"
            caller = call.get("caller") or "<UNKNOWN>"
            add_finding(
                risk_type="UNRESOLVED_PERFORM",
                risk_level="high",
                line=line_num,
                paragraph=caller,
                construct=f"PERFORM {target}",
                explanation=(
                    f"Paragraph '{caller}' calls undefined paragraph '{target}'."
                ),
                migration_consideration=(
                    "Verify whether the target paragraph resides in a missing "
                    "copybook or external subprogram before migration."
                ),
            )

        cycles = (dependency_graph.get("relationships") or {}).get("cycles") or []
        for cycle in cycles:
            if isinstance(cycle, list) and cycle:
                cycle_str = " -> ".join(str(c) for c in cycle)
                add_finding(
                    risk_type="CONTROL_FLOW_CYCLE",
                    risk_level="medium",
                    line=0,
                    construct=cycle_str,
                    explanation=(
                        f"Cyclic paragraph call chain detected: {cycle_str}."
                    ),
                    migration_consideration=(
                        "Review recursive or mutually calling paragraphs to avoid "
                        "StackOverflowError when converting to Java methods."
                    ),
                )

    # Sort findings by source line number and assign sequential IDs
    raw_findings.sort(key=lambda item: (item["line"], item["risk_type"]))
    summary = {"high": 0, "medium": 0, "low": 0}
    for idx, finding in enumerate(raw_findings, start=1):
        finding["risk_id"] = f"RISK-{idx:03d}"
        lvl = finding["risk_level"]
        if lvl in summary:
            summary[lvl] += 1

    if summary["high"] > 0:
        overall_risk = "high"
    elif summary["medium"] > 0:
        overall_risk = "medium"
    elif summary["low"] > 0:
        overall_risk = "low"
    else:
        overall_risk = "none"

    return {
        "success": True,
        "file_path": file_path,
        "file_name": file_name,
        "program_id": program_id,
        "overall_risk": overall_risk,
        "total_findings": len(raw_findings),
        "summary": summary,
        "findings": raw_findings,
        "warnings": warnings,
        "errors": [],
    }


def analyze_risks_from_source(
    source: str,
    file_path: str = "<memory>",
) -> Dict[str, Any]:
    """Parse COBOL source text and run risk radar analysis."""
    if not isinstance(source, str):
        return {
            "success": False,
            "file_path": file_path,
            "file_name": Path(file_path).name if file_path else None,
            "program_id": None,
            "overall_risk": "none",
            "total_findings": 0,
            "summary": {"high": 0, "medium": 0, "low": 0},
            "findings": [],
            "warnings": [],
            "errors": ["Invalid COBOL source: expected a string."],
        }
    parsed = parse_cobol_source(source, file_path=file_path)
    return analyze_risks(parsed, source=source)


def analyze_risks_from_file(file_path: str) -> Dict[str, Any]:
    """Parse a COBOL file from disk and run risk radar analysis."""
    parsed = parse_cobol_file(file_path)
    return analyze_risks(parsed)
