"""Java 21 single-file compilation and execution runner."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

WORKSPACE_TEMP_DIR = Path(__file__).resolve().parent / "workspace_temp"
SUBPROCESS_TIMEOUT_SECONDS = 10
_CLASS_PATTERN = re.compile(r"\b(?:public\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)\b")


@dataclass(frozen=True)
class JavaRunResult:
    """Result of compiling and executing a single-file Java 21 program."""

    success: bool
    stdout: str
    stderr: str
    returncode: int
    class_name: str
    stage: str  # "compile" or "run"
    error: str | None = None


def _find_jdk_tool(tool_name: str) -> str | None:
    """Locate `javac` or `java`, preferring JDK 21 installations on Windows."""
    exe_suffix = ".exe" if os.name == "nt" else ""
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        candidate = Path(java_home) / "bin" / f"{tool_name}{exe_suffix}"
        if candidate.is_file():
            return str(candidate)

    if os.name == "nt":
        search_roots = [
            Path("C:/Program Files/Eclipse Adoptium"),
            Path("C:/Program Files/Java"),
            Path("C:/Program Files/Microsoft"),
        ]
        for root in search_roots:
            if not root.is_dir():
                continue
            for jdk_dir in sorted(root.glob("jdk-21*"), reverse=True):
                candidate = jdk_dir / "bin" / f"{tool_name}{exe_suffix}"
                if candidate.is_file():
                    return str(candidate)

    on_path = shutil.which(tool_name)
    if on_path:
        return on_path
    return None


def _strip_comments(java_source: str) -> str:
    """Remove Java single-line and block comments before class-name parsing."""
    no_block = re.sub(r"/\*.*?\*/", " ", java_source, flags=re.DOTALL)
    return re.sub(r"//.*", "", no_block)


def extract_class_name(java_source: str, default: str = "Main") -> str:
    """Extract the primary Java class name from source code."""
    cleaned = _strip_comments(java_source)
    public_match = re.search(
        r"\bpublic\s+class\s+([A-Za-z_][A-Za-z0-9_]*)\b", cleaned
    )
    if public_match:
        return public_match.group(1)

    any_match = _CLASS_PATTERN.search(cleaned)
    if any_match:
        return any_match.group(1)
    return default


def compile_java(
    java_source: str,
    class_name: str | None = None,
) -> tuple[Path | None, str, JavaRunResult | None]:
    """Compile a single-file Java 21 program into a temporary directory.

    Returns `(class_dir, resolved_class, None)` on success, or
    `(None, resolved_class, failure_result)` on compilation failure.
    Caller is responsible for removing `class_dir` when finished.
    """
    resolved_class = class_name or extract_class_name(java_source)
    javac_bin = _find_jdk_tool("javac")
    java_bin = _find_jdk_tool("java")

    if not javac_bin or not java_bin:
        return (
            None,
            resolved_class,
            JavaRunResult(
                success=False,
                stdout="",
                stderr="JDK javac/java executable not found.",
                returncode=1,
                class_name=resolved_class,
                stage="compile",
                error="JDK javac/java executable not found.",
            ),
        )

    run_dir = WORKSPACE_TEMP_DIR / f"java_{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    source_file = run_dir / f"{resolved_class}.java"

    try:
        source_file.write_text(java_source, encoding="utf-8")
        compile_proc = subprocess.run(
            [javac_bin, "-J-XX:TieredStopAtLevel=1", str(source_file)],
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            shell=False,
        )
        if compile_proc.returncode != 0:
            err_msg = (
                compile_proc.stderr.strip()
                or compile_proc.stdout.strip()
                or "Java compilation failed"
            )
            shutil.rmtree(run_dir, ignore_errors=True)
            return (
                None,
                resolved_class,
                JavaRunResult(
                    success=False,
                    stdout=(compile_proc.stdout or "")[:4000],
                    stderr=(compile_proc.stderr or "")[:4000],
                    returncode=compile_proc.returncode,
                    class_name=resolved_class,
                    stage="compile",
                    error=err_msg[:4000],
                ),
            )
        return run_dir, resolved_class, None
    except subprocess.TimeoutExpired:
        shutil.rmtree(run_dir, ignore_errors=True)
        return (
            None,
            resolved_class,
            JavaRunResult(
                success=False,
                stdout="",
                stderr="Java execution timed out after 10 seconds.",
                returncode=-1,
                class_name=resolved_class,
                stage="compile",
                error="Java execution timed out after 10 seconds.",
            ),
        )
    except Exception:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise


def run_compiled_java(
    class_dir: Path,
    class_name: str,
    stdin_data: str = "",
) -> JavaRunResult:
    """Execute a pre-compiled Java class from `class_dir` with `stdin_data`."""
    java_bin = _find_jdk_tool("java")
    if not java_bin:
        return JavaRunResult(
            success=False,
            stdout="",
            stderr="JDK javac/java executable not found.",
            returncode=1,
            class_name=class_name,
            stage="run",
            error="JDK javac/java executable not found.",
        )
    try:
        run_proc = subprocess.run(
            [java_bin, "-XX:TieredStopAtLevel=1", "-Xms16m", "-Xmx64m", "-cp", str(class_dir), class_name],
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            shell=False,
        )
        return JavaRunResult(
            success=run_proc.returncode == 0,
            stdout=(run_proc.stdout or "")[:4000],
            stderr=(run_proc.stderr or "")[:4000],
            returncode=run_proc.returncode,
            class_name=class_name,
            stage="run",
            error=None
            if run_proc.returncode == 0
            else ((run_proc.stderr or "").strip()[:4000] or "Java runtime error"),
        )
    except subprocess.TimeoutExpired:
        return JavaRunResult(
            success=False,
            stdout="",
            stderr="Java execution timed out after 10 seconds.",
            returncode=-1,
            class_name=class_name,
            stage="run",
            error="Java execution timed out after 10 seconds.",
        )


def run_java(
    java_source: str,
    stdin_data: str = "",
    class_name: str | None = None,
) -> JavaRunResult:
    """Compile and run a single-file Java 21 program in `workspace_temp/`."""
    class_dir, resolved_class, compile_err = compile_java(
        java_source=java_source,
        class_name=class_name,
    )
    if compile_err is not None or class_dir is None:
        return compile_err or JavaRunResult(
            success=False,
            stdout="",
            stderr="Java compilation failed",
            returncode=1,
            class_name=resolved_class,
            stage="compile",
            error="Java compilation failed",
        )
    try:
        return run_compiled_java(
            class_dir=class_dir,
            class_name=resolved_class,
            stdin_data=stdin_data,
        )
    finally:
        shutil.rmtree(class_dir, ignore_errors=True)
