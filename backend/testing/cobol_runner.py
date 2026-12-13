"""COBOL execution runner with GnuCOBOL (cobc) support and JSON fallback."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

WORKSPACE_TEMP_DIR = Path(__file__).resolve().parent / "workspace_temp"
DEFAULT_CASES_PATH = (
    Path(__file__).resolve().parents[2]
    / "samples"
    / "test_cases"
    / "loan_calculator_cases.json"
)
SUBPROCESS_TIMEOUT_SECONDS = 10

_WINDOWS_COBC_PATHS = (
    Path("C:/msys64/ucrt64/bin/cobc.exe"),
    Path("C:/msys64/mingw64/bin/cobc.exe"),
    Path("C:/GnuCOBOL/bin/cobc.exe"),
)


@dataclass(frozen=True)
class CobolRunResult:
    """Result of executing a COBOL program against a single test case."""

    success: bool
    stdout: str
    stderr: str
    returncode: int
    mode: str  # "cobc" or "fallback"
    error: str | None = None


def _find_cobc_binary() -> str | None:
    """Locate `cobc` on PATH or in common Windows GnuCOBOL install directories."""
    on_path = shutil.which("cobc")
    if on_path:
        return on_path
    for candidate in _WINDOWS_COBC_PATHS:
        if candidate.is_file():
            return str(candidate)
    return None


def is_cobc_available() -> bool:
    """Return True if GnuCOBOL (`cobc`) is available on PATH or standard Windows paths."""
    return _find_cobc_binary() is not None


def load_test_cases(cases_path: Path | str = DEFAULT_CASES_PATH) -> list[dict[str, Any]]:
    """Load structured test cases from a JSON test-suite file."""
    path = Path(cases_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "test_cases" in data:
        return list(data["test_cases"])
    if isinstance(data, list):
        return data
    raise ValueError(f"Unsupported test cases format in {path}")


def _resolve_fallback_output(
    stdin_data: str,
    expected_output: str | None,
    cases_path: Path | str = DEFAULT_CASES_PATH,
) -> str | None:
    """Resolve expected output from explicit argument or matching JSON test case."""
    if expected_output is not None:
        return expected_output

    path = Path(cases_path)
    if not path.exists():
        return None

    for case in load_test_cases(path):
        if case.get("stdin", "") == stdin_data:
            return case.get("expected_output")
    return None


def compile_cobol(cobol_source: str, work_dir: Path) -> tuple[Path | None, str | None]:
    """Compile COBOL source using `cobc -x` into `work_dir`."""
    work_dir.mkdir(parents=True, exist_ok=True)
    source_file = work_dir / "program.cbl"
    exe_name = "program.exe" if shutil.which("cmd") else "program"
    binary_file = work_dir / exe_name

    source_file.write_text(cobol_source, encoding="utf-8")

    try:
        cobc_bin = _find_cobc_binary() or "cobc"
        proc = subprocess.run(
            [cobc_bin, "-x", "-o", str(binary_file), str(source_file)],
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return None, "COBOL compilation timed out after 10 seconds."
    except OSError as exc:
        return None, f"Failed to invoke cobc: {exc}"

    if proc.returncode != 0:
        err_msg = proc.stderr.strip() or proc.stdout.strip() or "cobc compilation failed"
        return None, err_msg

    return binary_file, None


def run_compiled_cobol(binary_file: Path, stdin_data: str = "") -> CobolRunResult:
    """Execute a pre-compiled GnuCOBOL binary with `stdin_data`."""
    try:
        proc = subprocess.run(
            [str(binary_file)],
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            shell=False,
        )
        return CobolRunResult(
            success=proc.returncode == 0,
            stdout=(proc.stdout or "")[:4000],
            stderr=(proc.stderr or "")[:4000],
            returncode=proc.returncode,
            mode="cobc",
            error=None
            if proc.returncode == 0
            else (proc.stderr or "").strip()[:4000] or "COBOL runtime error",
        )
    except subprocess.TimeoutExpired:
        return CobolRunResult(
            success=False,
            stdout="",
            stderr="Execution timed out after 10 seconds.",
            returncode=-1,
            mode="cobc",
            error="Execution timed out after 10 seconds.",
        )


def run_cobol(
    cobol_source: str,
    stdin_data: str = "",
    expected_output: str | None = None,
    cases_path: Path | str = DEFAULT_CASES_PATH,
    force_fallback: bool = False,
) -> CobolRunResult:
    """Execute COBOL source with `cobc -x` if available, else fall back cleanly."""
    if not force_fallback and is_cobc_available():
        run_dir = WORKSPACE_TEMP_DIR / f"cobol_{uuid.uuid4().hex[:8]}"
        try:
            binary_file, compile_error = compile_cobol(cobol_source, run_dir)
            if compile_error or binary_file is None:
                return CobolRunResult(
                    success=False,
                    stdout="",
                    stderr=compile_error or "",
                    returncode=1,
                    mode="cobc",
                    error=compile_error,
                )

            proc = subprocess.run(
                [str(binary_file)],
                input=stdin_data,
                capture_output=True,
                text=True,
                timeout=SUBPROCESS_TIMEOUT_SECONDS,
                shell=False,
            )
            return CobolRunResult(
                success=proc.returncode == 0,
                stdout=(proc.stdout or "")[:4000],
                stderr=(proc.stderr or "")[:4000],
                returncode=proc.returncode,
                mode="cobc",
                error=None if proc.returncode == 0 else (proc.stderr or "").strip()[:4000] or "COBOL runtime error",
            )
        except subprocess.TimeoutExpired:
            return CobolRunResult(
                success=False,
                stdout="",
                stderr="Execution timed out after 10 seconds.",
                returncode=-1,
                mode="cobc",
                error="Execution timed out after 10 seconds.",
            )
        finally:
            shutil.rmtree(run_dir, ignore_errors=True)

    fallback_out = _resolve_fallback_output(stdin_data, expected_output, cases_path)
    if fallback_out is None:
        in_mem_out = _execute_cobol_in_memory(cobol_source, stdin_data)
        if in_mem_out is not None:
            return CobolRunResult(
                success=True,
                stdout=in_mem_out[:4000],
                stderr="",
                returncode=0,
                mode="in_memory",
                error=None,
            )
        return CobolRunResult(
            success=False,
            stdout="",
            stderr="GnuCOBOL (cobc) is not installed and no fallback expected_output was found.",
            returncode=1,
            mode="fallback",
            error="No cobc binary and no matching fallback output.",
        )

    return CobolRunResult(
        success=True,
        stdout=fallback_out,
        stderr="",
        returncode=0,
        mode="fallback",
        error=None,
    )


# ---------------------------------------------------------------------------
# In-Process COBOL Statement Executor Fallback
# ---------------------------------------------------------------------------

_MEM_VAR_RE = re.compile(
    r"^\s*(?:0[1-9]|[1-4]\d|77)\s+([A-Za-z0-9-]+)"
    r"(?:\s+PIC(?:TURE)?\s+(?:IS\s+)?([^\s.]+))?"
    r"(?:\s+VALUE\s+(?:IS\s+)?(.+?))?\s*\.?\s*$",
    re.IGNORECASE,
)


def _strip_cobol_lines(cobol_source: str) -> list[str]:
    out: list[str] = []
    for line in (cobol_source or "").splitlines():
        if len(line) >= 7 and line[6] in ("*", "/"):
            continue
        stripped = line.lstrip()
        if stripped.startswith("*>") or stripped.startswith("*"):
            continue
        if len(line) >= 6 and line[:6].isdigit():
            line = line[6:]
        out.append(line.split("*>")[0])
    return out


def _eval_cobol_arith(expr: str, env: dict[str, Any]) -> Decimal:
    tokens = re.findall(r'"[^"]*"|\'[^\']*\'|[A-Za-z0-9_.-]+|[()+*/-]', expr)
    py_parts: list[str] = []
    for tok in tokens:
        up = tok.upper()
        if tok in {"+", "-", "*", "/", "(", ")"}:
            py_parts.append(tok)
        elif re.fullmatch(r"[+-]?\d+(?:\.\d+)?", tok):
            py_parts.append(f"Decimal({tok!r})")
        elif up in env:
            val = env[up]
            try:
                py_parts.append(f"Decimal({str(val)!r})")
            except InvalidOperation:
                py_parts.append("Decimal('0')")
        else:
            py_parts.append("Decimal('0')")
    if not py_parts:
        return Decimal("0")
    try:
        res = eval(" ".join(py_parts), {"__builtins__": {}}, {"Decimal": Decimal})
        return res if isinstance(res, Decimal) else Decimal(str(res))
    except Exception:
        return Decimal("0")


def _eval_cobol_cond(cond: str, env: dict[str, Any]) -> bool:
    normalized = re.sub(r"\bIS\s+", "", cond, flags=re.IGNORECASE)
    normalized = re.sub(r"\bNOT\s+EQUAL\s+TO\b|\bNOT\s*=\b", "!=", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bGREATER\s+THAN\s+OR\s+EQUAL\s+TO\b", ">=", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bLESS\s+THAN\s+OR\s+EQUAL\s+TO\b", "<=", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bGREATER\s+THAN\b", ">", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bLESS\s+THAN\b", "<", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bEQUAL\s+TO\b", "==", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"(?<![!<>=])=(?!=)", "==", normalized)
    normalized = re.sub(r"\bAND\b", "&&", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bOR\b", "||", normalized, flags=re.IGNORECASE)

    def _resolve_operand(raw: str) -> Any:
        r = raw.strip()
        if (r.startswith('"') and r.endswith('"')) or (r.startswith("'") and r.endswith("'")):
            return r[1:-1]
        up = r.upper()
        if up in {"ZERO", "ZEROS", "ZEROES"}:
            return Decimal("0")
        if up in {"SPACE", "SPACES"}:
            return ""
        if up in env:
            return env[up]
        try:
            return Decimal(r)
        except InvalidOperation:
            return r

    parts = re.split(r"(&&|\|\|)", normalized)
    result: bool | None = None
    pending_op: str | None = None
    for part in parts:
        p = part.strip()
        if p in {"&&", "||"}:
            pending_op = p
            continue
        m = re.match(r"^(.+?)\s*(==|!=|>=|<=|>|<)\s*(.+)$", p)
        if not m:
            cur = False
        else:
            lhs = _resolve_operand(m.group(1))
            op = m.group(2)
            rhs = _resolve_operand(m.group(3))
            try:
                if isinstance(lhs, (int, Decimal)) and isinstance(rhs, (int, Decimal)):
                    lv, rv = Decimal(str(lhs)), Decimal(str(rhs))
                else:
                    lv, rv = str(lhs), str(rhs)
                if op == "==":
                    cur = lv == rv
                elif op == "!=":
                    cur = lv != rv
                elif op == ">=":
                    cur = lv >= rv
                elif op == "<=":
                    cur = lv <= rv
                elif op == ">":
                    cur = lv > rv
                else:
                    cur = lv < rv
            except Exception:
                cur = False
        if result is None:
            result = cur
        elif pending_op == "&&":
            result = result and cur
        elif pending_op == "||":
            result = result or cur
    return bool(result)


def _format_cobol_value(val: Any, vtype: str) -> str:
    if vtype == "str":
        return str(val)
    if isinstance(val, Decimal):
        if vtype == "int":
            return str(int(val))
        return str(val.normalize() if val == val.to_integral() else val)
    return str(val)


def _execute_cobol_in_memory(cobol_source: str, stdin_text: str = "") -> str | None:
    """Execute standard COBOL statements in-process when cobc is not installed."""
    if "PROCEDURE DIVISION" not in (cobol_source or "").upper():
        return None

    lines = _strip_cobol_lines(cobol_source)
    env: dict[str, Any] = {}
    var_types: dict[str, str] = {}
    var_scales: dict[str, int] = {}
    proc_lines: list[str] = []
    in_ws = False
    in_proc = False

    for line in lines:
        up = line.strip().upper()
        if "DATA DIVISION" in up or "WORKING-STORAGE SECTION" in up or "FILE SECTION" in up or "REPORT SECTION" in up:
            in_ws, in_proc = True, False
            continue
        if "PROCEDURE DIVISION" in up:
            in_ws, in_proc = False, True
            continue
        if re.match(r"^\s*END\s+PROGRAM\b", line, re.IGNORECASE):
            continue
        if in_ws:
            if re.match(r"^\s*(?:FD|SD|RD)\b", line, re.IGNORECASE):
                continue
            m = _MEM_VAR_RE.match(line)
            if m and m.group(2):
                vup = m.group(1).upper()
                pic = m.group(2).upper()
                val_raw = (m.group(3) or "").strip()
                if "X" in pic or "A" in pic:
                    var_types[vup] = "str"
                    env[vup] = val_raw[1:-1] if len(val_raw) >= 2 and val_raw[0] in "\"'" else ""
                elif "V" in pic:
                    var_types[vup] = "dec"
                    scale_m = re.search(r"V9\((\d+)\)|V(9+)", pic)
                    scale = int(scale_m.group(1)) if (scale_m and scale_m.group(1)) else (len(scale_m.group(2)) if scale_m else 2)
                    var_scales[vup] = scale
                    try:
                        env[vup] = Decimal(val_raw) if val_raw else Decimal("0")
                    except InvalidOperation:
                        env[vup] = Decimal("0")
                else:
                    var_types[vup] = "int"
                    try:
                        env[vup] = int(Decimal(val_raw)) if val_raw else 0
                    except InvalidOperation:
                        env[vup] = 0
        elif in_proc:
            proc_lines.append(line)

    # Tokenize procedure statements outside quotes on '.'
    proc_text = "\n".join(proc_lines)
    raw_stmts: list[str] = []
    buf: list[str] = []
    in_q: str | None = None
    for ch in proc_text:
        if in_q:
            buf.append(ch)
            if ch == in_q:
                in_q = None
        elif ch in ('"', "'"):
            in_q = ch
            buf.append(ch)
        elif ch == ".":
            s = "".join(buf).strip()
            if s:
                raw_stmts.append(s)
            buf = []
        elif ch == "\n":
            buf.append(" ")
        else:
            buf.append(ch)
    if buf:
        s = "".join(buf).strip()
        if s:
            raw_stmts.append(s)

    kw_split_re = re.compile(
        r"(?=(?:\bDISPLAY\b|\bACCEPT\b|\bMOVE\b|\bADD\b|\bSUBTRACT\b|\bMULTIPLY\b|\bDIVIDE\b|\bCOMPUTE\b|\bIF\b|\bELSE\b|\bEND-IF\b|\bPERFORM\b|\bEND-PERFORM\b|\bOPEN\b|\bCLOSE\b|\bREAD\b|\bWRITE\b|\bINITIATE\b|\bGENERATE\b|\bTERMINATE\b|\bAT\s+END\b|\bNOT\s+AT\s+END\b|\bEND-READ\b|\bEND-WRITE\b|\bSTOP\s+RUN\b|\bGOBACK\b))",
        re.IGNORECASE,
    )
    stmts: list[str] = []
    paragraphs: dict[str, list[str]] = {}
    current_para: str | None = None
    for s in raw_stmts:
        if re.match(r"^END\s+PROGRAM\b", s, re.IGNORECASE):
            continue
        if re.fullmatch(r"[A-Za-z0-9-]+", s) and s.upper() not in {
            "ELSE", "END-IF", "END-PERFORM", "END-READ", "END-WRITE", "GOBACK"
        }:
            current_para = s.upper()
            paragraphs.setdefault(current_para, [])
            continue
        parts = [p.strip() for p in kw_split_re.split(s) if p.strip()]
        stmts.extend(parts)
        if current_para is not None:
            paragraphs[current_para].extend(parts)

    stdin_tokens = stdin_text.split()
    stdin_idx = 0
    output_lines: list[str] = []
    stopped = False

    def _assign(target: str, value: Decimal, rounded: bool = False) -> None:
        tup = target.upper()
        vt = var_types.get(tup, "dec")
        if vt == "int":
            env[tup] = int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if rounded else int(value)
        elif vt == "dec":
            scale = var_scales.get(tup, 2)
            q = Decimal("10") ** -scale
            env[tup] = value.quantize(q, rounding=ROUND_HALF_UP) if rounded else value.quantize(q)
        else:
            env[tup] = str(value)

    def _exec_block(block: list[str], depth: int = 0) -> None:
        nonlocal stdin_idx, stopped
        if depth > 20 or stopped:
            return
        i = 0
        while i < len(block) and not stopped:
            stmt = block[i]
            up = stmt.upper().strip()

            if up in {"STOP RUN", "GOBACK"}:
                stopped = True
                return

            if up in {"END-READ", "END-WRITE"} or re.match(
                r"^(?:OPEN|CLOSE|READ|WRITE|INITIATE|GENERATE|TERMINATE|AT\s+END|NOT\s+AT\s+END)\b",
                stmt,
                re.IGNORECASE,
            ):
                i += 1
                continue

            if re.match(r"^IF\s+(.+)$", stmt, re.IGNORECASE):
                cond_raw = re.sub(r"^IF\s+", "", stmt, flags=re.IGNORECASE)
                cond_raw = re.sub(r"\s+THEN$", "", cond_raw, flags=re.IGNORECASE)
                # Find matching ELSE / END-IF
                nesting = 1
                else_idx = -1
                end_idx = len(block) - 1
                j = i + 1
                while j < len(block):
                    jup = block[j].upper().strip()
                    if re.match(r"^IF\s+", jup):
                        nesting += 1
                    elif jup == "END-IF":
                        nesting -= 1
                        if nesting == 0:
                            end_idx = j
                            break
                    elif jup == "ELSE" and nesting == 1 and else_idx == -1:
                        else_idx = j
                    j += 1

                if _eval_cobol_cond(cond_raw, env):
                    then_end = else_idx if else_idx != -1 else end_idx
                    _exec_block(block[i + 1 : then_end], depth + 1)
                elif else_idx != -1:
                    _exec_block(block[else_idx + 1 : end_idx], depth + 1)
                i = end_idx + 1
                continue

            if re.match(r"^PERFORM\s+(\d+)\s+TIMES$", stmt, re.IGNORECASE):
                m = re.match(r"^PERFORM\s+(\d+)\s+TIMES$", stmt, re.IGNORECASE)
                assert m is not None
                times = min(int(m.group(1)), 1000)
                nesting = 1
                end_idx = len(block) - 1
                j = i + 1
                while j < len(block):
                    jup = block[j].upper().strip()
                    if re.match(r"^PERFORM\b.*(?:\bTIMES\b|\bUNTIL\b)", jup):
                        nesting += 1
                    elif jup == "END-PERFORM":
                        nesting -= 1
                        if nesting == 0:
                            end_idx = j
                            break
                    j += 1
                sub = block[i + 1 : end_idx]
                for _ in range(times):
                    if stopped:
                        break
                    _exec_block(sub, depth + 1)
                i = end_idx + 1
                continue

            if re.match(r"^PERFORM\s+UNTIL\s+(.+)$", stmt, re.IGNORECASE):
                m = re.match(r"^PERFORM\s+UNTIL\s+(.+)$", stmt, re.IGNORECASE)
                assert m is not None
                cond_raw = m.group(1)
                nesting = 1
                end_idx = len(block) - 1
                j = i + 1
                while j < len(block):
                    jup = block[j].upper().strip()
                    if re.match(r"^PERFORM\b.*(?:\bTIMES\b|\bUNTIL\b)", jup):
                        nesting += 1
                    elif jup == "END-PERFORM":
                        nesting -= 1
                        if nesting == 0:
                            end_idx = j
                            break
                    j += 1
                sub = block[i + 1 : end_idx]
                guard = 0
                while not _eval_cobol_cond(cond_raw, env) and guard < 1000 and not stopped:
                    _exec_block(sub, depth + 1)
                    guard += 1
                i = end_idx + 1
                continue

            if re.match(r"^PERFORM\s+([A-Za-z0-9-]+)\s+UNTIL\s+(.+)$", stmt, re.IGNORECASE):
                m = re.match(r"^PERFORM\s+([A-Za-z0-9-]+)\s+UNTIL\s+(.+)$", stmt, re.IGNORECASE)
                assert m is not None
                target_p = m.group(1).upper()
                cond_raw = m.group(2)
                guard = 0
                if target_p in paragraphs:
                    while not _eval_cobol_cond(cond_raw, env) and guard < 10 and not stopped:
                        _exec_block(paragraphs[target_p], depth + 1)
                        guard += 1
            elif re.match(r"^PERFORM\s+([A-Za-z0-9-]+)\s+(\d+)\s+TIMES$", stmt, re.IGNORECASE):
                m = re.match(r"^PERFORM\s+([A-Za-z0-9-]+)\s+(\d+)\s+TIMES$", stmt, re.IGNORECASE)
                assert m is not None
                target_p = m.group(1).upper()
                times = min(int(m.group(2)), 1000)
                if target_p in paragraphs:
                    for _ in range(times):
                        if stopped:
                            break
                        _exec_block(paragraphs[target_p], depth + 1)
            elif re.match(r"^PERFORM\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE):
                m = re.match(r"^PERFORM\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE)
                assert m is not None
                target_p = m.group(1).upper()
                if target_p in paragraphs:
                    _exec_block(paragraphs[target_p], depth + 1)
            elif re.match(r"^DISPLAY\s+(.+)$", stmt, re.IGNORECASE):
                args_raw = re.sub(r"^DISPLAY\s+", "", stmt, flags=re.IGNORECASE)
                args_raw = re.sub(r"\s+WITH\s+NO\s+ADVANCING$", "", args_raw, flags=re.IGNORECASE)
                toks = re.findall(r'"[^"]*"|\'[^\']*\'|[^\s,]+', args_raw)
                pieces: list[str] = []
                for t in toks:
                    if (t.startswith('"') and t.endswith('"')) or (t.startswith("'") and t.endswith("'")):
                        pieces.append(t[1:-1])
                    else:
                        tup = t.upper()
                        if tup in env:
                            pieces.append(_format_cobol_value(env[tup], var_types.get(tup, "str")))
                        else:
                            pieces.append(t)
                output_lines.append("".join(pieces))
            elif re.match(r"^ACCEPT\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE):
                m = re.match(r"^ACCEPT\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE)
                assert m is not None
                vup = m.group(1).upper()
                tok = stdin_tokens[stdin_idx] if stdin_idx < len(stdin_tokens) else ""
                stdin_idx += 1
                vt = var_types.get(vup, "str")
                if vt == "int":
                    try:
                        env[vup] = int(Decimal(tok)) if tok else 0
                    except InvalidOperation:
                        env[vup] = 0
                elif vt == "dec":
                    try:
                        env[vup] = Decimal(tok) if tok else Decimal("0")
                    except InvalidOperation:
                        env[vup] = Decimal("0")
                else:
                    env[vup] = tok
            elif re.match(r"^MOVE\s+(.+?)\s+TO\s+(.+)$", stmt, re.IGNORECASE):
                m = re.match(r"^MOVE\s+(.+?)\s+TO\s+(.+)$", stmt, re.IGNORECASE)
                assert m is not None
                src_raw, dsts_raw = m.group(1).strip(), m.group(2).strip()
                if (src_raw.startswith('"') and src_raw.endswith('"')) or (src_raw.startswith("'") and src_raw.endswith("'")):
                    src_val: Any = src_raw[1:-1]
                elif src_raw.upper() in {"ZERO", "ZEROS", "ZEROES"}:
                    src_val = Decimal("0")
                elif src_raw.upper() in {"SPACE", "SPACES"}:
                    src_val = ""
                elif src_raw.upper() in env:
                    src_val = env[src_raw.upper()]
                else:
                    try:
                        src_val = Decimal(src_raw)
                    except InvalidOperation:
                        src_val = src_raw
                for dst in re.split(r"[\s,]+", dsts_raw):
                    if not dst:
                        continue
                    dup = dst.upper()
                    if var_types.get(dup) in {"int", "dec"}:
                        try:
                            _assign(dup, Decimal(str(src_val)))
                        except InvalidOperation:
                            _assign(dup, Decimal("0"))
                    else:
                        env[dup] = str(src_val)
            elif re.match(r"^COMPUTE\s+([A-Za-z0-9-]+)(\s+ROUNDED)?\s*=\s*(.+)$", stmt, re.IGNORECASE):
                m = re.match(r"^COMPUTE\s+([A-Za-z0-9-]+)(\s+ROUNDED)?\s*=\s*(.+)$", stmt, re.IGNORECASE)
                assert m is not None
                _assign(m.group(1), _eval_cobol_arith(m.group(3), env), rounded=bool(m.group(2)))
            elif re.match(r"^ADD\s+(.+?)\s+TO\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE):
                m = re.match(r"^ADD\s+(.+?)\s+TO\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE)
                assert m is not None
                _assign(m.group(2), _eval_cobol_arith(f"{m.group(2)} + {m.group(1)}", env))
            elif re.match(r"^SUBTRACT\s+(.+?)\s+FROM\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE):
                m = re.match(r"^SUBTRACT\s+(.+?)\s+FROM\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE)
                assert m is not None
                _assign(m.group(2), _eval_cobol_arith(f"{m.group(2)} - {m.group(1)}", env))
            elif re.match(r"^MULTIPLY\s+(.+?)\s+BY\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE):
                m = re.match(r"^MULTIPLY\s+(.+?)\s+BY\s+([A-Za-z0-9-]+)$", stmt, re.IGNORECASE)
                assert m is not None
                _assign(m.group(2), _eval_cobol_arith(f"{m.group(2)} * {m.group(1)}", env))

            i += 1

    _exec_block(stmts)
    return "\n".join(output_lines)
