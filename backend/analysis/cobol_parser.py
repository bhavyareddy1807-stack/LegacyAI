"""COBOL source file parser for LegacyX AI.

Reads fixed- or free-format COBOL source files, preserves exact 1-based line
numbers, strips sequence numbers and comments, extracts DATA DIVISION
declarations with inferred Java types, extracts PROCEDURE DIVISION paragraphs
and statements, and reports unsupported syntax as warnings without crashing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# COBOL verbs and block-delimiter keywords recognized in PROCEDURE DIVISION.
SUPPORTED_STATEMENTS = {
    "IF",
    "ELSE",
    "END-IF",
    "EVALUATE",
    "WHEN",
    "END-EVALUATE",
    "COMPUTE",
    "MOVE",
    "PERFORM",
    "END-PERFORM",
    "MULTIPLY",
    "DIVIDE",
    "ADD",
    "SUBTRACT",
    "ACCEPT",
    "DISPLAY",
    "STOP",
    "EXIT",
    "GOBACK",
    "CALL",
    "GO",
    "READ",
    "WRITE",
    "OPEN",
    "CLOSE",
    "INITIATE",
    "GENERATE",
    "TERMINATE",
    "INITIALIZE",
    "SET",
    "CONTINUE",
    "NEXT",
}

CORE_CONTROL_AND_MATH = {
    "IF",
    "ELSE",
    "EVALUATE",
    "COMPUTE",
    "MOVE",
    "PERFORM",
    "MULTIPLY",
    "DIVIDE",
}

DIVISION_PATTERN = re.compile(
    r"^\s*(IDENTIFICATION|ID|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b",
    re.IGNORECASE,
)
SECTION_PATTERN = re.compile(
    r"^\s*([A-Z0-9-]+)\s+SECTION\s*\.?\s*$",
    re.IGNORECASE,
)
PROGRAM_ID_PATTERN = re.compile(
    r"^\s*PROGRAM-ID\s*\.?\s*([A-Z0-9-]+)",
    re.IGNORECASE,
)
PARAGRAPH_PATTERN = re.compile(
    r"^\s*([A-Z0-9][A-Z0-9-]*)\s*\.\s*$",
    re.IGNORECASE,
)
DATA_ITEM_PATTERN = re.compile(
    r"^\s*(\d{2})\s+([A-Z0-9-]+)(.*)$",
    re.IGNORECASE,
)
PIC_PATTERN = re.compile(
    r"\bPIC(?:TURE)?\s+(?:IS\s+)?([^\s.]+)",
    re.IGNORECASE,
)
USAGE_PATTERN = re.compile(
    r"\b(?:USAGE\s+(?:IS\s+)?)?(COMP(?:-[1-5])?|COMPUTATIONAL(?:-[1-5])?|BINARY|PACKED-DECIMAL|DISPLAY)\b",
    re.IGNORECASE,
)
VALUE_PATTERN = re.compile(
    r"\bVALUE\s+(?:IS\s+)?(.+?)(?=\s+(?:PIC|PICTURE|USAGE|OCCURS|COMP|BINARY|PACKED-DECIMAL)\b|\s*$)",
    re.IGNORECASE,
)
OCCURS_PATTERN = re.compile(
    r"\bOCCURS\s+(\d+)(?:\s+TO\s+(\d+))?\s+TIMES\b",
    re.IGNORECASE,
)
IDENTIFIER_PATTERN = re.compile(r"\b[A-Z][A-Z0-9-]*\b", re.IGNORECASE)

COBOL_NON_VARIABLE_KEYWORDS = SUPPORTED_STATEMENTS | {
    "TO",
    "FROM",
    "BY",
    "GIVING",
    "INTO",
    "ROUNDED",
    "REMAINDER",
    "ON",
    "SIZE",
    "ERROR",
    "NOT",
    "AND",
    "OR",
    "IS",
    "EQUAL",
    "GREATER",
    "LESS",
    "THAN",
    "RUN",
    "UNTIL",
    "VARYING",
    "TIMES",
    "THRU",
    "THROUGH",
    "OTHER",
    "TRUE",
    "FALSE",
    "ZERO",
    "ZEROS",
    "ZEROES",
    "SPACE",
    "SPACES",
    "LOW-VALUE",
    "LOW-VALUES",
    "HIGH-VALUE",
    "HIGH-VALUES",
    "ALL",
    "OF",
    "IN",
    "USING",
    "RETURNING",
    "END-COMPUTE",
    "END-MULTIPLY",
    "END-DIVIDE",
    "END-ADD",
    "END-SUBTRACT",
    "END-CALL",
    "END-READ",
    "END-WRITE",
}


def _strip_sequence_and_comments(
    raw_line: str,
) -> Tuple[Optional[str], bool]:
    """Normalize a single COBOL source line.

    Removes fixed-format sequence numbers in columns 1-6 when present, handles
    column-7 comment/continuation indicators, and strips ``*>`` inline comments.

    Returns:
        A tuple ``(cleaned_text, is_continuation)``. ``cleaned_text`` is
        ``None`` when the line is a comment or blank.
    """
    line = raw_line.rstrip("\r\n")
    if not line.strip():
        return None, False

    is_continuation = False

    # Detect fixed-format columns 1-6 (sequence area) + column 7 (indicator).
    if len(line) >= 7:
        seq_area = line[:6]
        indicator = line[6]
        is_fixed_seq = (
            seq_area.isspace()
            or seq_area.isdigit()
            or (seq_area.strip().isdigit() and indicator in {" ", "*", "/", "-", "D", "d"})
        )
        if is_fixed_seq and indicator in {" ", "*", "/", "-", "D", "d"}:
            if indicator in {"*", "/"}:
                return None, False
            if indicator == "-":
                is_continuation = True
            line = line[7:]
    elif line.strip().isdigit():
        # Sequence-number-only short line
        return None, False

    stripped = line.lstrip()
    if not stripped:
        return None, False

    # Free-format comment lines starting with '*>' or '*' in column 1
    if stripped.startswith("*>") or stripped.startswith("*"):
        return None, False

    # Strip inline '*>' comments outside string literals
    in_single = False
    in_double = False
    idx = 0
    while idx < len(line) - 1:
        ch = line[idx]
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "*" and line[idx + 1] == ">" and not in_single and not in_double:
            line = line[:idx]
            break
        idx += 1

    cleaned = line.strip()
    if not cleaned:
        return None, False
    return cleaned, is_continuation


def _count_pic_digits(pic_body: str) -> Tuple[int, bool]:
    """Count integer/decimal digits in a PIC clause and detect decimals."""
    upper = pic_body.upper()
    has_decimal = "V" in upper or "." in upper or "P" in upper

    # Expand repetition factors like 9(7) -> 9999999
    expanded = re.sub(
        r"([9XASVZP.])\((\d+)\)",
        lambda m: m.group(1) * int(m.group(2)),
        upper,
    )
    digit_count = expanded.count("9")
    return digit_count, has_decimal


def infer_java_type(
    pic_clause: Optional[str],
    usage: Optional[str] = None,
    level: Optional[str] = None,
    warnings: Optional[List[str]] = None,
    line_number: Optional[int] = None,
) -> str:
    """Infer an appropriate Java type from a COBOL PIC clause and USAGE.

    Args:
        pic_clause: The COBOL PIC specification (e.g. ``9(7)V99``, ``X(10)``).
        usage: Optional USAGE clause (e.g. ``COMP-3``, ``BINARY``).
        level: Optional COBOL level number (e.g. ``01``, ``88``).
        warnings: Optional list to append warnings to on unrecognized PICs.
        line_number: Optional 1-based line number for warning context.

    Returns:
        Inferred Java type name such as ``int``, ``long``, ``String``,
        ``BigDecimal``, ``boolean``, or ``Object``.
    """
    if level == "88":
        return "boolean"

    if not pic_clause:
        return "Object"

    upper_pic = pic_clause.upper().strip()
    upper_usage = (usage or "").upper().strip()

    if "X" in upper_pic or "A" in upper_pic:
        return "String"

    if "9" in upper_pic or "S" in upper_pic or "Z" in upper_pic:
        digit_count, has_decimal = _count_pic_digits(upper_pic)
        if has_decimal:
            return "BigDecimal"
        if "COMP-1" in upper_usage or "COMP-2" in upper_usage:
            return "BigDecimal"
        if digit_count <= 9:
            return "int"
        if digit_count <= 18:
            return "long"
        return "BigDecimal"

    if warnings is not None:
        loc = f"Line {line_number}: " if line_number is not None else ""
        warnings.append(
            f"{loc}Unrecognized PIC clause '{pic_clause}'; defaulting Java type to String."
        )
    return "String"


def _extract_variables_from_text(
    text: str,
    known_variables: Optional[set[str]] = None,
) -> List[str]:
    """Extract candidate COBOL variable names from a statement string."""
    # Remove string literals first
    without_strings = re.sub(r"'[^']*'|\"[^\"]*\"", " ", text)
    tokens = IDENTIFIER_PATTERN.findall(without_strings)
    result: List[str] = []
    seen: set[str] = set()
    for tok in tokens:
        upper = tok.upper()
        if upper in COBOL_NON_VARIABLE_KEYWORDS:
            continue
        if known_variables is not None and known_variables and upper not in known_variables:
            # Keep hyphenated identifiers or known variables; skip bare noise
            if "-" not in upper:
                continue
        if upper not in seen:
            seen.add(upper)
            result.append(upper)
    return result


def _parse_data_declaration(
    text: str,
    start_line: int,
    section: str,
    warnings: List[str],
) -> Optional[Dict[str, Any]]:
    """Parse a complete DATA DIVISION item declaration."""
    clean = text.rstrip(".").strip()
    match = DATA_ITEM_PATTERN.match(clean)
    if not match:
        warnings.append(
            f"Line {start_line}: Unable to parse DATA DIVISION item '{clean}'."
        )
        return None

    level = match.group(1)
    name = match.group(2).upper()
    rest = match.group(3).strip()

    pic_match = PIC_PATTERN.search(rest)
    pic_clause = pic_match.group(1).upper() if pic_match else None

    usage_match = USAGE_PATTERN.search(rest)
    usage = usage_match.group(1).upper() if usage_match else None

    value_match = VALUE_PATTERN.search(rest)
    value = value_match.group(1).strip() if value_match else None

    occurs_match = OCCURS_PATTERN.search(rest)
    occurs = int(occurs_match.group(1)) if occurs_match else None

    java_type = infer_java_type(
        pic_clause=pic_clause,
        usage=usage,
        level=level,
        warnings=warnings,
        line_number=start_line,
    )

    return {
        "level": level,
        "name": name,
        "section": section,
        "pic": pic_clause,
        "usage": usage,
        "value": value,
        "occurs": occurs,
        "java_type": java_type,
        "line": start_line,
    }


def _parse_statement(
    raw_text: str,
    start_line: int,
    end_line: int,
    paragraph: str,
    known_variables: set[str],
    warnings: List[str],
) -> Dict[str, Any]:
    """Parse a single COBOL PROCEDURE DIVISION statement into a dictionary."""
    clean = raw_text.rstrip(".").strip()
    first_token = clean.split(None, 1)[0].upper() if clean else ""

    stmt_type = first_token if first_token in SUPPORTED_STATEMENTS else "UNSUPPORTED"
    if stmt_type == "UNSUPPORTED":
        warnings.append(
            f"Line {start_line}: Unsupported or unrecognized COBOL statement '{first_token}'."
        )

    stmt: Dict[str, Any] = {
        "type": stmt_type,
        "paragraph": paragraph,
        "line": start_line,
        "start_line": start_line,
        "end_line": end_line,
        "raw": clean,
        "variables": _extract_variables_from_text(clean, known_variables),
    }

    if stmt_type == "IF":
        stmt["condition"] = re.sub(r"^IF\s+", "", clean, flags=re.IGNORECASE).strip()
    elif stmt_type == "EVALUATE":
        stmt["subject"] = re.sub(r"^EVALUATE\s+", "", clean, flags=re.IGNORECASE).strip()
    elif stmt_type == "WHEN":
        stmt["condition"] = re.sub(r"^WHEN\s+", "", clean, flags=re.IGNORECASE).strip()
    elif stmt_type == "COMPUTE":
        comp_match = re.match(
            r"^COMPUTE\s+([A-Z0-9-]+)(\s+ROUNDED)?\s*=\s*(.+)$",
            clean,
            re.IGNORECASE,
        )
        if comp_match:
            stmt["target"] = comp_match.group(1).upper()
            stmt["rounded"] = bool(comp_match.group(2))
            stmt["expression"] = comp_match.group(3).strip()
        else:
            warnings.append(
                f"Line {start_line}: Could not fully parse COMPUTE syntax '{clean}'."
            )
    elif stmt_type == "MOVE":
        move_match = re.match(
            r"^MOVE\s+(.+?)\s+TO\s+(.+)$",
            clean,
            re.IGNORECASE,
        )
        if move_match:
            stmt["source"] = move_match.group(1).strip()
            stmt["targets"] = [
                t.strip().upper()
                for t in re.split(r"[\s,]+", move_match.group(2).strip())
                if t.strip()
            ]
        else:
            warnings.append(
                f"Line {start_line}: Could not fully parse MOVE syntax '{clean}'."
            )
    elif stmt_type == "PERFORM":
        perf_match = re.match(
            r"^PERFORM\s+([A-Z0-9-]+)(?:\s+(.*))?$",
            clean,
            re.IGNORECASE,
        )
        if perf_match:
            target = perf_match.group(1).upper()
            if target not in {"UNTIL", "VARYING", "TIMES", "WITH"}:
                stmt["target"] = target
            if perf_match.group(2):
                stmt["clause"] = perf_match.group(2).strip()
    elif stmt_type in {"MULTIPLY", "DIVIDE", "ADD", "SUBTRACT"}:
        giving_match = re.search(r"\bGIVING\s+([A-Z0-9-]+)", clean, re.IGNORECASE)
        if giving_match:
            stmt["giving"] = giving_match.group(1).upper()

    return stmt


def parse_cobol_source(
    source: str,
    file_path: str = "<memory>",
) -> Dict[str, Any]:
    """Parse COBOL source text into a structured dictionary.

    Args:
        source: Raw COBOL source code.
        file_path: Source file path or label for metadata and diagnostics.

    Returns:
        Structured dictionary containing program metadata, divisions,
        DATA DIVISION variables with Java types, PROCEDURE DIVISION paragraphs
        with start/end lines, parsed statements, call dependencies, warnings,
        and errors.
    """
    raw_lines = source.splitlines()
    warnings: List[str] = []
    errors: List[str] = []

    program_id: Optional[str] = None
    divisions: Dict[str, Dict[str, int]] = {}
    current_division: Optional[str] = None
    current_data_section: str = "WORKING-STORAGE"

    variables: List[Dict[str, Any]] = []
    paragraphs: List[Dict[str, Any]] = []
    all_statements: List[Dict[str, Any]] = []
    dependencies: Dict[str, List[str]] = {}

    # Buffers for multi-line statements / declarations
    pending_data_lines: List[Tuple[int, str]] = []
    pending_stmt_lines: List[Tuple[int, str]] = []
    current_paragraph: Optional[Dict[str, Any]] = None

    def flush_data_item() -> None:
        if not pending_data_lines:
            return
        start_ln = pending_data_lines[0][0]
        combined = " ".join(txt for _, txt in pending_data_lines)
        item = _parse_data_declaration(
            combined, start_ln, current_data_section, warnings
        )
        if item is not None:
            variables.append(item)
        pending_data_lines.clear()

    def flush_statement() -> None:
        if not pending_stmt_lines:
            return
        start_ln = pending_stmt_lines[0][0]
        end_ln = pending_stmt_lines[-1][0]
        combined = " ".join(txt for _, txt in pending_stmt_lines)
        para_name = (
            current_paragraph["name"]
            if current_paragraph is not None
            else "<PROCEDURE-BODY>"
        )
        known_vars = {v["name"] for v in variables}
        stmt = _parse_statement(
            combined, start_ln, end_ln, para_name, known_vars, warnings
        )
        all_statements.append(stmt)
        if current_paragraph is not None:
            current_paragraph["statements"].append(stmt)
            current_paragraph["end_line"] = end_ln
            if stmt["type"] == "PERFORM" and "target" in stmt:
                target = stmt["target"]
                if target not in current_paragraph["calls"]:
                    current_paragraph["calls"].append(target)
                deps = dependencies.setdefault(current_paragraph["name"], [])
                if target not in deps:
                    deps.append(target)
        pending_stmt_lines.clear()

    for line_num, raw_line in enumerate(raw_lines, start=1):
        try:
            cleaned, is_continuation = _strip_sequence_and_comments(raw_line)
            if cleaned is None:
                continue

            # Check for DIVISION header
            div_match = DIVISION_PATTERN.match(cleaned)
            if div_match:
                flush_data_item()
                flush_statement()
                div_name = div_match.group(1).upper()
                if div_name == "ID":
                    div_name = "IDENTIFICATION"
                if current_division and current_division in divisions:
                    # Close previous division at the line before this one if not set
                    divisions[current_division].setdefault("end_line", line_num - 1)
                current_division = div_name
                divisions[div_name] = {"start_line": line_num, "end_line": line_num}
                continue

            if current_division and current_division in divisions:
                divisions[current_division]["end_line"] = line_num

            if current_division == "IDENTIFICATION":
                pid_match = PROGRAM_ID_PATTERN.match(cleaned)
                if pid_match:
                    program_id = pid_match.group(1).upper()
                continue

            if current_division == "DATA":
                sec_match = SECTION_PATTERN.match(cleaned)
                if sec_match:
                    flush_data_item()
                    current_data_section = sec_match.group(1).upper()
                    continue

                if re.match(r"^(?:FD|SD|RD)\b", cleaned, re.IGNORECASE):
                    flush_data_item()
                    if not cleaned.endswith("."):
                        pending_data_lines.append((line_num, cleaned))
                    continue

                if is_continuation and pending_data_lines:
                    pending_data_lines.append((line_num, cleaned))
                elif DATA_ITEM_PATTERN.match(cleaned):
                    flush_data_item()
                    pending_data_lines.append((line_num, cleaned))
                elif pending_data_lines:
                    pending_data_lines.append((line_num, cleaned))
                elif current_data_section in {"FILE", "REPORT"}:
                    # Standard FD/RD clauses (RECORD CONTAINS, REPORT IS, PAGE LIMIT, etc.)
                    continue
                else:
                    warnings.append(
                        f"Line {line_num}: Unrecognized DATA DIVISION line '{cleaned}'."
                    )

                if cleaned.endswith("."):
                    if pending_data_lines and re.match(
                        r"^(?:FD|SD|RD)\b", pending_data_lines[0][1], re.IGNORECASE
                    ):
                        pending_data_lines = []
                    else:
                        flush_data_item()
                continue

            if current_division == "PROCEDURE":
                if re.match(r"^END\s+PROGRAM\b", cleaned, re.IGNORECASE):
                    flush_statement()
                    continue

                sec_match = SECTION_PATTERN.match(cleaned)
                if sec_match:
                    flush_statement()
                    continue

                # Check for paragraph header (e.g., "CALCULATE-INTEREST.")
                para_match = PARAGRAPH_PATTERN.match(cleaned)
                if para_match:
                    candidate = para_match.group(1).upper()
                    if candidate not in SUPPORTED_STATEMENTS:
                        flush_statement()
                        current_paragraph = {
                            "name": candidate,
                            "start_line": line_num,
                            "end_line": line_num,
                            "statements": [],
                            "calls": [],
                        }
                        paragraphs.append(current_paragraph)
                        dependencies.setdefault(candidate, [])
                        continue

                # Determine if this line starts a new COBOL statement
                first_word = cleaned.split(None, 1)[0].rstrip(".").upper()
                if (
                    not is_continuation
                    and pending_stmt_lines
                    and first_word in SUPPORTED_STATEMENTS
                ):
                    flush_statement()

                pending_stmt_lines.append((line_num, cleaned))
                if cleaned.endswith(".") or first_word in {
                    "ELSE",
                    "END-IF",
                    "END-EVALUATE",
                    "END-PERFORM",
                    "CONTINUE",
                }:
                    flush_statement()
                continue

        except Exception as exc:  # pragma: no cover - defensive guard
            warnings.append(
                f"Line {line_num}: Unexpected parse error ({exc}); skipping line."
            )

    flush_data_item()
    flush_statement()

    path_obj = Path(file_path)
    return {
        "success": True,
        "file_path": str(path_obj),
        "file_name": path_obj.name,
        "program_id": program_id,
        "total_lines": len(raw_lines),
        "divisions": divisions,
        "variables": variables,
        "paragraphs": paragraphs,
        "statements": all_statements,
        "dependencies": dependencies,
        "warnings": warnings,
        "errors": errors,
    }


def parse_cobol_file(file_path: str) -> Dict[str, Any]:
    """Read and parse a COBOL source file from disk.

    Args:
        file_path: Path to the ``.cbl``, ``.cob``, or ``.cobol`` source file.

    Returns:
        Structured parse result dictionary compatible with FastAPI responses,
        rule extraction, and dependency graph generation.
    """
    path = Path(file_path).resolve()

    if not path.exists():
        return {
            "success": False,
            "file_path": str(path),
            "file_name": path.name,
            "program_id": None,
            "total_lines": 0,
            "divisions": {},
            "variables": [],
            "paragraphs": [],
            "statements": [],
            "dependencies": {},
            "warnings": [],
            "errors": [f"COBOL file does not exist: {path}"],
        }

    if not path.is_file():
        return {
            "success": False,
            "file_path": str(path),
            "file_name": path.name,
            "program_id": None,
            "total_lines": 0,
            "divisions": {},
            "variables": [],
            "paragraphs": [],
            "statements": [],
            "dependencies": {},
            "warnings": [],
            "errors": [f"Path is not a file: {path}"],
        }

    try:
        source = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {
            "success": False,
            "file_path": str(path),
            "file_name": path.name,
            "program_id": None,
            "total_lines": 0,
            "divisions": {},
            "variables": [],
            "paragraphs": [],
            "statements": [],
            "dependencies": {},
            "warnings": [],
            "errors": [f"Failed to read COBOL file '{path}': {exc}"],
        }

    return parse_cobol_source(source, file_path=str(path))
