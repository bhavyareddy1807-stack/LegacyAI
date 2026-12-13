"""Semgrep static security scanner for generated Java code with offline fallback."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.testing.java_runner import WORKSPACE_TEMP_DIR, extract_class_name

SEMGREP_TIMEOUT_SECONDS = 30

_SEMGREP_CACHE: dict[str, SemgrepScanResult] = {}
_CACHE_LOCK = threading.Lock()


def clear_semgrep_cache() -> None:
    """Clear the in-memory Semgrep SHA-256 cache."""
    with _CACHE_LOCK:
        _SEMGREP_CACHE.clear()


@dataclass(frozen=True)
class SemgrepScanResult:
    """Result of running Semgrep on generated Java source."""

    findings: list[dict[str, Any]]
    warnings: list[str]


def _find_semgrep() -> str | None:
    """Locate semgrep binary on PATH or inside the active Python/venv Scripts dir."""
    on_path = shutil.which("semgrep")
    if on_path:
        return on_path

    exe_suffix = ".exe" if os.name == "nt" else ""
    scripts_dir = Path(sys.executable).resolve().parent
    candidate = scripts_dir / f"semgrep{exe_suffix}"
    if candidate.is_file():
        return str(candidate)

    venv_candidate = (
        Path(__file__).resolve().parents[2]
        / ".venv"
        / ("Scripts" if os.name == "nt" else "bin")
        / f"semgrep{exe_suffix}"
    )
    if venv_candidate.is_file():
        return str(venv_candidate)

    return None


def _run_builtin_static_scan(java_code: str) -> list[dict[str, Any]]:
    """Instant (<2ms) built-in Python regex BigDecimal & security scanner."""
    findings: list[dict[str, Any]] = []
    code = java_code or ""
    if "Runtime.getRuntime().exec" in code or "ProcessBuilder" in code:
        findings.append(
            {
                "rule_id": "java.lang.security.command-injection",
                "severity": "WARNING",
                "message": "Potential command execution API detected.",
                "line": 1,
                "column": 1,
            }
        )
    if ("double " in code or "float " in code) and "BigDecimal" not in code and any(
        kw in code.lower() for kw in ("interest", "payment", "balance", "salary", "tax")
    ):
        findings.append(
            {
                "rule_id": "legacyx.java.bigdecimal-precision",
                "severity": "INFO",
                "message": "Consider BigDecimal for fixed-point COBOL financial arithmetic.",
                "line": 1,
                "column": 1,
            }
        )
    return findings


def scan_java_code(java_code: str, timeout: int = SEMGREP_TIMEOUT_SECONDS) -> SemgrepScanResult:
    """Run instant static audit and optional Semgrep p/java scan (when ENABLE_SEMGREP_CLI=1)."""
    cache_key = hashlib.sha256((java_code or "").encode("utf-8")).hexdigest()
    with _CACHE_LOCK:
        cached = _SEMGREP_CACHE.get(cache_key)
        if cached is not None:
            return SemgrepScanResult(
                findings=list(cached.findings),
                warnings=list(cached.warnings),
            )

    builtin_findings = _run_builtin_static_scan(java_code)
    if os.getenv("ENABLE_SEMGREP_CLI", "0").strip().lower() not in {"1", "true", "yes", "on"}:
        res = SemgrepScanResult(findings=builtin_findings, warnings=[])
        with _CACHE_LOCK:
            _SEMGREP_CACHE[cache_key] = res
        return res

    semgrep_bin = _find_semgrep()
    if not semgrep_bin:
        return SemgrepScanResult(
            findings=[],
            warnings=["Semgrep CLI not found; skipping static security scan."],
        )

    class_name = extract_class_name(java_code)
    scan_dir = WORKSPACE_TEMP_DIR / f"semgrep_{uuid.uuid4().hex[:8]}"
    scan_dir.mkdir(parents=True, exist_ok=True)
    java_file = scan_dir / f"{class_name}.java"

    try:
        java_file.write_text(java_code, encoding="utf-8")
        proc = subprocess.run(
            [
                semgrep_bin,
                "--config",
                "p/java",
                "--json",
                "--no-git-ignore",
                "--metrics=off",
                "--quiet",
                str(java_file),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return SemgrepScanResult(
            findings=[],
            warnings=[
                f"Semgrep scan timed out after {SEMGREP_TIMEOUT_SECONDS}s; continuing without findings."
            ],
        )
    except OSError as exc:
        return SemgrepScanResult(
            findings=[],
            warnings=[f"Semgrep unavailable ({exc}); skipping static security scan."],
        )
    finally:
        shutil.rmtree(scan_dir, ignore_errors=True)

    if not proc.stdout.strip():
        msg = proc.stderr.strip() or f"Semgrep exited with code {proc.returncode}"
        return SemgrepScanResult(
            findings=[],
            warnings=[f"Semgrep offline/error fallback: {msg}"],
        )

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return SemgrepScanResult(
            findings=[],
            warnings=["Semgrep returned non-JSON output; skipping findings."],
        )

    raw_results = payload.get("results", [])
    findings = [
        {
            "rule_id": item.get("check_id", "unknown"),
            "severity": item.get("extra", {}).get("severity", "INFO"),
            "message": item.get("extra", {}).get("message", ""),
            "line": item.get("start", {}).get("line", 0),
            "col": item.get("start", {}).get("col", 0),
        }
        for item in raw_results
    ]

    warnings: list[str] = []
    if proc.returncode not in (0, 1) and not findings:
        warnings.append(
            f"Semgrep exited with status {proc.returncode}; returning empty findings."
        )

    result = SemgrepScanResult(findings=findings, warnings=warnings)
    with _CACHE_LOCK:
        _SEMGREP_CACHE[cache_key] = SemgrepScanResult(
            findings=list(result.findings),
            warnings=list(result.warnings),
        )
    return result
