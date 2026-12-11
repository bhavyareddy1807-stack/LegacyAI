"""Business rule extractor for parsed COBOL programs in LegacyX AI.

Consumes the structured output produced by ``backend.analysis.cobol_parser``
and extracts traceable business rules for conditions, calculations,
assignments, arithmetic operations, and paragraph calls without altering the
original COBOL logic.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from backend.analysis.cobol_parser import parse_cobol_file


RULE_STATEMENT_TYPES = {
    "IF",
    "ELSE",
    "EVALUATE",
    "WHEN",
    "COMPUTE",
    "MOVE",
    "MULTIPLY",
    "DIVIDE",
    "PERFORM",
}

MULTIPLY_PATTERN = re.compile(
    r"^MULTIPLY\s+(.+?)\s+BY\s+(.+?)(?:\s+GIVING\s+([A-Z0-9-]+))?(?:\s+ROUNDED)?$",
    re.IGNORECASE,
)
DIVIDE_PATTERN = re.compile(
    r"^DIVIDE\s+(.+?)\s+(INTO|BY)\s+(.+?)(?:\s+GIVING\s+([A-Z0-9-]+))?(?:\s+REMAINDER\s+([A-Z0-9-]+))?(?:\s+ROUNDED)?$",
    re.IGNORECASE,
)


def _safe_int(value: Any, default: int = 0) -> int:
    """Convert a line number to int safely."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _build_line_range(start_line: int, end_line: int) -> List[int]:
    """Return an inclusive 1-based list of source line numbers."""
    if start_line <= 0:
        return []
    if end_line < start_line:
        return [start_line]
    return list(range(start_line, end_line + 1))


def _describe_if(
    stmt: Dict[str, Any],
    if_stack: List[str],
) -> Dict[str, Any]:
    condition = (stmt.get("condition") or "").strip()
    if not condition:
        raw = (stmt.get("raw") or "").strip()
        condition = re.sub(r"^IF\s+", "", raw, flags=re.IGNORECASE).strip()
    if_stack.append(condition or "<unspecified condition>")
    return {
        "category": "condition",
        "description": (
            f"If {condition}" if condition else "Conditional IF branch"
        ),
        "details": {"condition": condition} if condition else {},
    }


def _describe_else(if_stack: List[str]) -> Dict[str, Any]:
    parent_condition = if_stack[-1] if if_stack else None
    description = (
        f"Else branch when not ({parent_condition})"
        if parent_condition
        else "Else branch of preceding IF condition"
    )
    details: Dict[str, Any] = {}
    if parent_condition:
        details["negated_condition"] = parent_condition
    return {
        "category": "branch",
        "description": description,
        "details": details,
    }


def _describe_evaluate(
    stmt: Dict[str, Any],
    evaluate_stack: List[str],
) -> Dict[str, Any]:
    subject = (stmt.get("subject") or "").strip()
    if not subject:
        raw = (stmt.get("raw") or "").strip()
        subject = re.sub(r"^EVALUATE\s+", "", raw, flags=re.IGNORECASE).strip()
    evaluate_stack.append(subject or "<unspecified subject>")
    return {
        "category": "condition",
        "description": (
            f"Evaluate {subject}" if subject else "Evaluate multi-branch condition"
        ),
        "details": {"subject": subject} if subject else {},
    }


def _describe_when(
    stmt: Dict[str, Any],
    evaluate_stack: List[str],
) -> Dict[str, Any]:
    condition = (stmt.get("condition") or "").strip()
    if not condition:
        raw = (stmt.get("raw") or "").strip()
        condition = re.sub(r"^WHEN\s+", "", raw, flags=re.IGNORECASE).strip()
    subject = evaluate_stack[-1] if evaluate_stack else None
    if subject and condition:
        description = f"When {subject} matches {condition}"
    elif condition:
        description = f"When {condition}"
    else:
        description = "When branch of EVALUATE"

    details: Dict[str, Any] = {}
    if subject:
        details["subject"] = subject
    if condition:
        details["condition"] = condition
    return {
        "category": "branch",
        "description": description,
        "details": details,
    }


def _describe_compute(stmt: Dict[str, Any]) -> Dict[str, Any]:
    target = stmt.get("target")
    expression = stmt.get("expression")
    rounded = bool(stmt.get("rounded", False))
    raw = (stmt.get("raw") or "").strip()

    if target and expression:
        rounded_note = " (rounded)" if rounded else ""
        description = f"Compute {target} = {expression}{rounded_note}"
        details: Dict[str, Any] = {
            "target": target,
            "expression": expression,
            "rounded": rounded,
        }
    else:
        description = f"Compute calculation: {raw}" if raw else "Compute calculation"
        details = {"rounded": rounded} if rounded else {}

    return {
        "category": "calculation",
        "description": description,
        "details": details,
    }


def _describe_move(stmt: Dict[str, Any]) -> Dict[str, Any]:
    source = stmt.get("source")
    targets = stmt.get("targets")
    raw = (stmt.get("raw") or "").strip()

    if source is not None and isinstance(targets, list) and targets:
        target_str = ", ".join(str(t) for t in targets)
        description = f"Assign {source} to {target_str}"
        details: Dict[str, Any] = {"source": source, "targets": targets}
    else:
        description = f"Assign value: {raw}" if raw else "Move assignment"
        details = {}

    return {
        "category": "assignment",
        "description": description,
        "details": details,
    }


def _describe_multiply(stmt: Dict[str, Any]) -> Dict[str, Any]:
    raw = (stmt.get("raw") or "").strip()
    giving = stmt.get("giving")
    details: Dict[str, Any] = {}

    match = MULTIPLY_PATTERN.match(raw)
    if match:
        left = match.group(1).strip()
        right = match.group(2).strip()
        giving_target = (match.group(3) or giving or "").strip().upper() or None
        details["operands"] = [left, right]
        if giving_target:
            details["giving"] = giving_target
            description = f"Multiply {left} by {right} giving {giving_target}"
        else:
            description = f"Multiply {left} by {right}"
    else:
        if giving:
            details["giving"] = giving
        description = f"Multiply operation: {raw}" if raw else "Multiply operation"

    return {
        "category": "arithmetic",
        "description": description,
        "details": details,
    }


def _describe_divide(stmt: Dict[str, Any]) -> Dict[str, Any]:
    raw = (stmt.get("raw") or "").strip()
    giving = stmt.get("giving")
    details: Dict[str, Any] = {}

    match = DIVIDE_PATTERN.match(raw)
    if match:
        left = match.group(1).strip()
        preposition = match.group(2).upper()
        right = match.group(3).strip()
        giving_target = (match.group(4) or giving or "").strip().upper() or None
        remainder = match.group(5).strip().upper() if match.group(5) else None
        details["operands"] = [left, right]
        details["mode"] = preposition
        if giving_target:
            details["giving"] = giving_target
        if remainder:
            details["remainder"] = remainder

        if giving_target:
            description = (
                f"Divide {left} {preposition.lower()} {right} giving {giving_target}"
            )
        else:
            description = f"Divide {left} {preposition.lower()} {right}"
        if remainder:
            description += f" remainder {remainder}"
    else:
        if giving:
            details["giving"] = giving
        description = f"Divide operation: {raw}" if raw else "Divide operation"

    return {
        "category": "arithmetic",
        "description": description,
        "details": details,
    }


def _describe_perform(stmt: Dict[str, Any]) -> Dict[str, Any]:
    target = stmt.get("target")
    clause = stmt.get("clause")
    raw = (stmt.get("raw") or "").strip()
    details: Dict[str, Any] = {}

    if target:
        details["target"] = target
        description = f"Perform paragraph {target}"
        if clause:
            details["clause"] = clause
            description += f" ({clause})"
    elif clause:
        details["clause"] = clause
        description = f"Perform inline loop ({clause})"
    else:
        description = f"Perform: {raw}" if raw else "Perform statement"

    return {
        "category": "paragraph_call",
        "description": description,
        "details": details,
    }


def _collect_statements_by_paragraph(
    parsed_cobol: Dict[str, Any],
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Gather statements from ``paragraphs`` or top-level ``statements``."""
    paragraphs = parsed_cobol.get("paragraphs")
    if isinstance(paragraphs, list) and paragraphs:
        collected: List[Dict[str, Any]] = []
        for para in paragraphs:
            if not isinstance(para, dict):
                warnings.append("Skipped malformed paragraph entry in parser output.")
                continue
            para_name = para.get("name") or "<UNKNOWN-PARAGRAPH>"
            stmts = para.get("statements")
            if not isinstance(stmts, list):
                continue
            for stmt in stmts:
                if isinstance(stmt, dict):
                    merged = dict(stmt)
                    merged.setdefault("paragraph", para_name)
                    collected.append(merged)
                else:
                    warnings.append(
                        f"Paragraph {para_name}: Skipped malformed statement entry."
                    )
        if collected:
            return collected

    top_statements = parsed_cobol.get("statements")
    if isinstance(top_statements, list):
        return [s for s in top_statements if isinstance(s, dict)]

    return []


def extract_rules(parsed_cobol: Dict[str, Any]) -> Dict[str, Any]:
    """Extract structured, traceable business rules from COBOL parser output.

    Args:
        parsed_cobol: Dictionary returned by ``parse_cobol_file`` or
            ``parse_cobol_source``.

    Returns:
        Structured dictionary containing extracted ``rules``,
        ``rules_by_paragraph``, ``traceability`` items, category ``summary``,
        ``warnings``, and ``errors``.
    """
    if not isinstance(parsed_cobol, dict):
        return {
            "success": False,
            "file_path": None,
            "file_name": None,
            "program_id": None,
            "rules": [],
            "rules_by_paragraph": {},
            "total_rules": 0,
            "summary": {},
            "traceability": [],
            "warnings": [],
            "errors": ["Invalid parser output: expected a dictionary."],
        }

    file_path = parsed_cobol.get("file_path")
    file_name = parsed_cobol.get("file_name")
    program_id = parsed_cobol.get("program_id")
    parser_errors = parsed_cobol.get("errors")
    warnings: List[str] = list(parsed_cobol.get("warnings") or [])

    if parsed_cobol.get("success") is False:
        return {
            "success": False,
            "file_path": file_path,
            "file_name": file_name,
            "program_id": program_id,
            "rules": [],
            "rules_by_paragraph": {},
            "total_rules": 0,
            "summary": {},
            "traceability": [],
            "warnings": warnings,
            "errors": list(parser_errors or ["COBOL parsing failed."]),
        }

    statements = _collect_statements_by_paragraph(parsed_cobol, warnings)
    if not statements:
        warnings.append("No PROCEDURE DIVISION statements found to extract rules from.")

    rules: List[Dict[str, Any]] = []
    rules_by_paragraph: Dict[str, List[Dict[str, Any]]] = {}
    traceability: List[Dict[str, Any]] = []
    summary: Dict[str, int] = {}

    if_stack: List[str] = []
    evaluate_stack: List[str] = []
    current_para: Optional[str] = None
    rule_counter = 0

    for stmt in statements:
        stmt_type = str(stmt.get("type") or "").upper()
        paragraph = str(stmt.get("paragraph") or "<UNKNOWN-PARAGRAPH>")
        start_line = _safe_int(stmt.get("start_line") or stmt.get("line"), 0)
        end_line = _safe_int(stmt.get("end_line") or start_line, start_line)

        if paragraph != current_para:
            if_stack.clear()
            evaluate_stack.clear()
            current_para = paragraph

        if stmt_type == "END-IF":
            if if_stack:
                if_stack.pop()
            continue
        if stmt_type == "END-EVALUATE":
            if evaluate_stack:
                evaluate_stack.pop()
            continue

        if stmt_type == "UNSUPPORTED":
            line_note = f"Line {start_line}: " if start_line > 0 else ""
            msg = f"{line_note}Skipped unsupported statement during rule extraction."
            if msg not in warnings:
                warnings.append(msg)
            continue

        if stmt_type not in RULE_STATEMENT_TYPES:
            continue

        if start_line <= 0:
            warnings.append(
                f"Paragraph {paragraph}: Statement '{stmt_type}' missing valid line number."
            )

        if stmt_type == "IF":
            parsed_info = _describe_if(stmt, if_stack)
        elif stmt_type == "ELSE":
            parsed_info = _describe_else(if_stack)
        elif stmt_type == "EVALUATE":
            parsed_info = _describe_evaluate(stmt, evaluate_stack)
        elif stmt_type == "WHEN":
            parsed_info = _describe_when(stmt, evaluate_stack)
        elif stmt_type == "COMPUTE":
            parsed_info = _describe_compute(stmt)
        elif stmt_type == "MOVE":
            parsed_info = _describe_move(stmt)
        elif stmt_type == "MULTIPLY":
            parsed_info = _describe_multiply(stmt)
        elif stmt_type == "DIVIDE":
            parsed_info = _describe_divide(stmt)
        elif stmt_type == "PERFORM":
            parsed_info = _describe_perform(stmt)
        else:  # pragma: no cover - guarded by RULE_STATEMENT_TYPES
            continue

        rule_counter += 1
        rule_id = f"RULE-{rule_counter:03d}"
        cobol_lines = _build_line_range(start_line, end_line)
        variables = stmt.get("variables")
        if not isinstance(variables, list):
            variables = []

        rule = {
            "rule_id": rule_id,
            "category": parsed_info["category"],
            "statement_type": stmt_type,
            "paragraph": paragraph,
            "line": start_line,
            "start_line": start_line,
            "end_line": end_line,
            "cobol_lines": cobol_lines,
            "description": parsed_info["description"],
            "raw": stmt.get("raw") or "",
            "variables": variables,
            "details": parsed_info["details"],
        }

        rules.append(rule)
        rules_by_paragraph.setdefault(paragraph, []).append(rule)
        summary[parsed_info["category"]] = summary.get(parsed_info["category"], 0) + 1
        traceability.append(
            {
                "cobol_paragraph": paragraph,
                "cobol_lines": cobol_lines,
                "java_method": None,
                "java_lines": None,
                "rule_summary": parsed_info["description"],
            }
        )

    return {
        "success": True,
        "file_path": file_path,
        "file_name": file_name,
        "program_id": program_id,
        "rules": rules,
        "rules_by_paragraph": rules_by_paragraph,
        "total_rules": len(rules),
        "summary": summary,
        "traceability": traceability,
        "warnings": warnings,
        "errors": [],
    }


def extract_rules_from_file(file_path: str) -> Dict[str, Any]:
    """Parse a COBOL file and extract its business rules.

    Args:
        file_path: Path to the COBOL source file.

    Returns:
        Structured rule extraction dictionary.
    """
    parsed = parse_cobol_file(file_path)
    return extract_rules(parsed)
