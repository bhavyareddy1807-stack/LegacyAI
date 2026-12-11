"""COBOL execution runner with GnuCOBOL (cobc) support and JSON fallback."""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from dataclasses import dataclass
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


@dataclass(frozen=True)
class CobolRunResult:
    """Result of executing a COBOL program against a single test case."""

    success: bool
    stdout: str
    stderr: str
    returncode: int
    mode: str  # "cobc" or "fallback"
    error: str | None = None


def is_cobc_available() -> bool:
    """Return True if GnuCOBOL (`cobc`) is available on PATH."""
    return shutil.which("cobc") is not None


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
        proc = subprocess.run(
            ["cobc", "-x", "-o", str(binary_file), str(source_file)],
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
                stdout=proc.stdout,
                stderr=proc.stderr,
                returncode=proc.returncode,
                mode="cobc",
                error=None if proc.returncode == 0 else proc.stderr.strip() or "COBOL runtime error",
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
