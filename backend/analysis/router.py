"""FastAPI router for repository discovery and COBOL analysis endpoints."""

from __future__ import annotations

from collections import OrderedDict
import hashlib
from pathlib import Path
import threading
from typing import Any, Dict, List

from fastapi import APIRouter

from backend.analysis.cobol_parser import parse_cobol_file, parse_cobol_source
from backend.analysis.dependency_graph import build_dependency_graph
from backend.analysis.repo_scanner import resolve_repo_path, scan_repository
from backend.analysis.risk_radar import analyze_risks
from backend.analysis.rule_extractor import extract_rules
from backend.schemas import (
    StageRequest,
    TraceabilityItem,
    UnifiedResponse,
    extract_inline_cobol,
)

router = APIRouter(prefix="/api", tags=["Analysis"])
_ANALYSIS_CACHE: OrderedDict[str, UnifiedResponse] = OrderedDict()
_ANALYSIS_CACHE_MAX = 32
_ANALYSIS_CACHE_LOCK = threading.Lock()


def _dedupe_messages(*message_lists: List[str]) -> List[str]:
    """Combine multiple message lists while preserving order and uniqueness."""
    seen: set[str] = set()
    result: List[str] = []
    for msgs in message_lists:
        for msg in msgs:
            if msg and msg not in seen:
                seen.add(msg)
                result.append(msg)
    return result


@router.post("/discover", response_model=UnifiedResponse)
def discover_repository(request: StageRequest) -> UnifiedResponse:
    """Scan a repository directory and return discovered COBOL source files."""
    inline_cobol = extract_inline_cobol(request)
    if inline_cobol:
        uploaded_names = [
            str(item.get("name"))
            for item in (request.files or [])
            if isinstance(item, dict) and item.get("name")
        ]
        if not uploaded_names:
            uploaded_names = [request.file_name or "pasted_program.cbl"]
        return UnifiedResponse(
            success=True,
            stage="discovery",
            status="completed",
            data={
                "repo_path": str(resolve_repo_path(request.repo_path)),
                "cobol_files": uploaded_names,
                "total_files": len(uploaded_names),
            },
            errors=[],
            warnings=[],
        )

    scan_result = scan_repository(request.repo_path)
    errors = list(scan_result.get("errors") or [])
    warnings: List[str] = []

    if not scan_result.get("success"):
        return UnifiedResponse(
            success=False,
            stage="discovery",
            status="failed",
            data={
                "repo_path": scan_result.get("repo_path", request.repo_path),
                "cobol_files": [],
                "total_files": 0,
            },
            errors=errors,
            warnings=warnings,
        )

    total_files = int(scan_result.get("total_files", 0))
    if total_files == 0:
        warnings.append(
            f"No COBOL source files found in repository: {scan_result.get('repo_path')}"
        )

    status = "warning" if warnings else "completed"
    return UnifiedResponse(
        success=True,
        stage="discovery",
        status=status,
        data={
            "repo_path": scan_result.get("repo_path"),
            "cobol_files": scan_result.get("cobol_files", []),
            "total_files": total_files,
        },
        errors=[],
        warnings=warnings,
    )


@router.post("/analyze", response_model=UnifiedResponse)
def analyze_cobol(request: StageRequest) -> UnifiedResponse:
    """Parse a COBOL file (or inline COBOL source) and run rules, graph, and risk radar."""
    repo_root = resolve_repo_path(request.repo_path)
    inline_cobol = extract_inline_cobol(request)

    if inline_cobol:
        target_label = request.file_name or "pasted_program.cbl"
        target_file = Path(target_label)
        raw_cobol_code = inline_cobol
        parsed = parse_cobol_source(inline_cobol, file_path=target_label)
    else:
        if not repo_root.exists() or not repo_root.is_dir():
            return UnifiedResponse(
                success=False,
                stage="analysis",
                status="failed",
                data={
                    "repo_path": str(repo_root),
                    "file_name": request.file_name,
                },
                errors=[f"Repository path does not exist or is not a directory: {repo_root}"],
                warnings=[],
                traceability=[],
            )

        target_file = (repo_root / request.file_name).resolve()
        raw_cobol_code = (
            target_file.read_text(encoding="utf-8", errors="replace")
            if target_file.is_file()
            else ""
        )
        parsed = parse_cobol_file(str(target_file))
    if not parsed.get("success"):
        return UnifiedResponse(
            success=False,
            stage="analysis",
            status="failed",
            data={
                "repo_path": str(repo_root),
                "file_name": request.file_name,
                "file_path": str(target_file),
            },
            errors=list(parsed.get("errors") or [f"Failed to parse COBOL file: {target_file}"]),
            warnings=list(parsed.get("warnings") or []),
            traceability=[],
        )

    cache_key = hashlib.sha256(
        f"{repo_root}\0{request.file_name}\0{raw_cobol_code}".encode("utf-8")
    ).hexdigest()
    with _ANALYSIS_CACHE_LOCK:
        cached_res = _ANALYSIS_CACHE.get(cache_key)
        if cached_res is not None:
            _ANALYSIS_CACHE.move_to_end(cache_key)
            return cached_res.model_copy(deep=True)

    rules_result = extract_rules(parsed)
    graph_result = build_dependency_graph(parsed, extracted_rules=rules_result)
    risk_result = analyze_risks(parsed, dependency_graph=graph_result)

    errors = _dedupe_messages(
        list(parsed.get("errors") or []),
        list(rules_result.get("errors") or []),
        list(graph_result.get("errors") or []),
        list(risk_result.get("errors") or []),
    )
    warnings = _dedupe_messages(
        list(parsed.get("warnings") or []),
        list(rules_result.get("warnings") or []),
        list(graph_result.get("warnings") or []),
        list(risk_result.get("warnings") or []),
    )

    traceability_items = [
        TraceabilityItem(**item)
        for item in (rules_result.get("traceability") or [])
        if isinstance(item, dict)
    ]

    if errors:
        return UnifiedResponse(
            success=False,
            stage="analysis",
            status="failed",
            data={
                "repo_path": str(repo_root),
                "file_name": parsed.get("file_name"),
                "file_path": parsed.get("file_path"),
                "program_id": parsed.get("program_id"),
            },
            errors=errors,
            warnings=warnings,
            traceability=traceability_items,
        )

    status = "warning" if warnings else "completed"
    data: Dict[str, Any] = {
        "repo_path": str(repo_root),
        "file_name": parsed.get("file_name"),
        "file_path": parsed.get("file_path"),
        "program_id": parsed.get("program_id"),
        "cobol_code": raw_cobol_code,
        "total_lines": parsed.get("total_lines", 0),
        "divisions": parsed.get("divisions", {}),
        "variables": parsed.get("variables", []),
        "paragraphs": parsed.get("paragraphs", []),
        "statements": parsed.get("statements", []),
        "rules": {
            "total_rules": rules_result.get("total_rules", 0),
            "summary": rules_result.get("summary", {}),
            "rules_by_paragraph": rules_result.get("rules_by_paragraph", {}),
            "items": rules_result.get("rules", []),
        },
        "dependency_graph": {
            "total_nodes": graph_result.get("total_nodes", 0),
            "total_edges": graph_result.get("total_edges", 0),
            "nodes": graph_result.get("nodes", []),
            "edges": graph_result.get("edges", []),
            "adjacency": graph_result.get("adjacency", {}),
            "relationships": graph_result.get("relationships", {}),
            "variable_dependencies": graph_result.get("variable_dependencies", {}),
            "unresolved_calls": graph_result.get("unresolved_calls", []),
        },
        "risk_radar": {
            "overall_risk": risk_result.get("overall_risk", "none"),
            "total_findings": risk_result.get("total_findings", 0),
            "summary": risk_result.get("summary", {}),
            "findings": risk_result.get("findings", []),
        },
    }

    res = UnifiedResponse(
        success=True,
        stage="analysis",
        status=status,
        data=data,
        errors=[],
        warnings=warnings,
        traceability=traceability_items,
    )
    with _ANALYSIS_CACHE_LOCK:
        _ANALYSIS_CACHE[cache_key] = res.model_copy(deep=True)
        _ANALYSIS_CACHE.move_to_end(cache_key)
        if len(_ANALYSIS_CACHE) > _ANALYSIS_CACHE_MAX:
            _ANALYSIS_CACHE.popitem(last=False)
    return res
