
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]


def resolve_repo_path(repo_path: str) -> Path:
    """Resolve a repository path, falling back to REPO_ROOT/samples when needed."""
    candidate = Path(repo_path)
    resolved = candidate.resolve()
    if resolved.exists():
        return resolved

    if not candidate.is_absolute():
        from_root = (REPO_ROOT / repo_path.lstrip("./\\")).resolve()
        if from_root.exists():
            return from_root

        if candidate.name == "samples":
            samples_dir = (REPO_ROOT / "samples").resolve()
            if samples_dir.exists():
                return samples_dir

    return resolved


def scan_repository(repo_path: str) -> Dict[str, Any]:
    """
    Scan a repository directory and identify COBOL source files.
    """
    root = resolve_repo_path(repo_path)

    if not root.exists():
        return {
            "success": False,
            "repo_path": str(root),
            "cobol_files": [],
            "total_files": 0,
            "errors": [f"Repository path does not exist: {root}"],
        }

    if not root.is_dir():
        return {
            "success": False,
            "repo_path": str(root),
            "cobol_files": [],
            "total_files": 0,
            "errors": [f"Repository path is not a directory: {root}"],
        }

    extensions = {".cbl", ".cob", ".cobol"}

    cobol_files: List[str] = []

    for file_path in root.rglob("*"):
        if file_path.is_file() and file_path.suffix.lower() in extensions:
            cobol_files.append(str(file_path.relative_to(root)))

    return {
        "success": True,
        "repo_path": str(root),
        "cobol_files": sorted(cobol_files),
        "total_files": len(cobol_files),
        "errors": [],
    }