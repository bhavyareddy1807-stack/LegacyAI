"""Deterministic sanitizer for LLM-generated Java 21 code.

Fixes common compiler errors observed on migrated COBOL programs:
1. Invalid 2-arg and 3-arg BigDecimal.multiply/add/subtract overloads with RoundingMode
   (including nested parentheses inside arguments).
2. Missing standard imports (java.util.Scanner, java.math.BigDecimal, java.math.RoundingMode).
"""

from __future__ import annotations

import re
from typing import List, Tuple

_STANDARD_IMPORTS: Tuple[Tuple[str, str, str], ...] = (
    ("Scanner", "import java.util.Scanner;", "import java.util.*;"),
    ("BigDecimal", "import java.math.BigDecimal;", "import java.math.*;"),
    ("RoundingMode", "import java.math.RoundingMode;", "import java.math.*;"),
)

_BIGDECIMAL_CALL_RE = re.compile(r"\.(multiply|add|subtract)\s*\(")
_ROUNDING_MODE_RE = re.compile(r"^RoundingMode\.[A-Z_]+$")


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
    """Rewrite invalid 2-arg and 3-arg BigDecimal multiply/add/subtract calls.

    Handles nested parentheses in arguments, e.g.:
      monthlyInterest.multiply(loanYearsValue.multiply(new BigDecimal("12")), 2, RoundingMode.HALF_UP)
    becomes:
      monthlyInterest.multiply(loanYearsValue.multiply(new BigDecimal("12"))).setScale(2, RoundingMode.HALF_UP)
    """
    if not java_code:
        return java_code, 0

    total_fixes = 0
    code = java_code

    # Iterate until a pass makes no changes (handles nested invalid calls cleanly).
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
                expr = args[0]
                replacement = f".{method}({expr}).setScale(2, RoundingMode.HALF_UP)"
            elif len(args) == 3 and _ROUNDING_MODE_RE.match(args[2]):
                expr = args[0]
                replacement = f".{method}({expr}).setScale(2, RoundingMode.HALF_UP)"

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
    # Insert right after a package declaration if one is present, otherwise at the top.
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
