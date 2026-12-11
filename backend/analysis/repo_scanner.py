
from pathlib import Path
from typing import Any, Dict, List

def scan_repository(repo_path: str) -> Dict[str, Any]:
    """
    Scan a repository directory and identify COBOL source files.
    """
    root = Path(repo_path).resolve()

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