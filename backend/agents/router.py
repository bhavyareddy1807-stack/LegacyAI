"""FastAPI router exposing migration, review, repair, parallel, and run-all endpoints."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

from fastapi import APIRouter

from backend.agents.runtime import (
    MAX_ATTEMPTS,
    is_fallback_cache_enabled,
    run_agent_with_budget,
    run_migration,
    run_parallel_agents,
    run_repair,
    run_review,
)
from backend.analysis.cobol_parser import parse_cobol_source
from backend.analysis.dependency_graph import build_dependency_graph
from backend.analysis.repo_scanner import resolve_repo_path
from backend.analysis.risk_radar import analyze_risks
from backend.analysis.rule_extractor import extract_rules
from backend.schemas import (
    StageRequest,
    TraceabilityItem,
    UnifiedResponse,
    extract_inline_cobol,
)
from backend.testing.semgrep_scanner import scan_java_code

router = APIRouter(prefix="/api", tags=["agents"])


def _resolve_cobol_source(req: StageRequest) -> tuple[str, str | None]:
    """Return COBOL source from request or repo_path/file_name, or an error string."""
    inline_cobol = extract_inline_cobol(req)
    if inline_cobol:
        return inline_cobol, None

    file_path = os.path.join(str(resolve_repo_path(req.repo_path)), req.file_name)
    if not os.path.isfile(file_path):
        return "", f"COBOL source is empty and file was not found: {file_path}"

    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError as exc:
        return "", f"Failed to read COBOL source file {file_path}: {exc}"

    if not content.strip():
        return "", f"COBOL source file is empty: {file_path}"

    return content, None


def _optional_cobol_source(req: StageRequest) -> str:
    """Return inline cobol_code or read from repo_path/file_name if present."""
    inline_cobol = extract_inline_cobol(req)
    if inline_cobol:
        return inline_cobol
    file_path = os.path.join(str(resolve_repo_path(req.repo_path)), req.file_name)
    if os.path.isfile(file_path):
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""
    return ""


def _run_static_analysis_sync(cobol_code: str, java_code: str = "") -> UnifiedResponse:
    """Run deterministic COBOL rule/risk extraction and optional Java Semgrep scan."""
    data: Dict[str, Any] = {}
    warnings: List[str] = []

    if cobol_code.strip():
        parsed = parse_cobol_source(cobol_code)
        rules_res = extract_rules(parsed)
        graph_res = build_dependency_graph(parsed, extracted_rules=rules_res)
        risk_res = analyze_risks(parsed, dependency_graph=graph_res)
        data["rules"] = list(rules_res.get("rules") or rules_res.get("items") or [])
        data["risks"] = list(risk_res.get("findings") or risk_res.get("risks") or [])

    if java_code.strip():
        semgrep_res = scan_java_code(java_code)
        data["semgrep_findings"] = semgrep_res.findings
        data["semgrep_summary"] = f"{len(semgrep_res.findings)} Semgrep finding(s)"
        warnings.extend(semgrep_res.warnings)

    return UnifiedResponse(
        success=True,
        stage="analysis",
        status="completed",
        data=data,
        warnings=warnings,
    )


@router.post("/migrate", response_model=UnifiedResponse)
async def migrate_endpoint(req: StageRequest) -> UnifiedResponse:
    """Migrate a COBOL file or inline COBOL source into Java 21."""
    cobol_code, error_msg = _resolve_cobol_source(req)
    if error_msg:
        return UnifiedResponse(
            success=False,
            stage="migration",
            status="failed",
            errors=[error_msg],
        )

    return await run_agent_with_budget(
        "migration",
        run_migration,
        cobol_code=cobol_code,
        extracted_rules=req.extracted_rules,
        file_name=req.file_name,
        cache_payload={
            "cobol_code": cobol_code,
            "extracted_rules": req.extracted_rules or [],
            "file_name": req.file_name,
        },
    )


@router.post("/review", response_model=UnifiedResponse)
async def review_endpoint(req: StageRequest) -> UnifiedResponse:
    """Audit generated Java code against COBOL source and extracted rules."""
    cobol_code = _optional_cobol_source(req)
    java_code = req.java_code or ""
    return await run_agent_with_budget(
        "review",
        run_review,
        cobol_code=cobol_code,
        extracted_rules=req.extracted_rules,
        java_code=java_code,
        cache_payload={
            "cobol_code": cobol_code,
            "extracted_rules": req.extracted_rules or [],
            "java_code": java_code,
            "fallback": is_fallback_cache_enabled(),
        },
    )


@router.post("/repair", response_model=UnifiedResponse)
async def repair_endpoint(req: StageRequest) -> UnifiedResponse:
    """Apply a bounded targeted patch to generated Java code."""
    cobol_code = _optional_cobol_source(req)
    java_code = req.java_code or ""
    return await run_agent_with_budget(
        "repair",
        run_repair,
        cobol_code=cobol_code,
        java_code=java_code,
        extracted_rules=req.extracted_rules,
        findings=req.findings,
        test_errors=req.test_errors or "",
        attempt_count=req.attempt_count,
        file_name=req.file_name,
        cache_payload={
            "cobol_code": cobol_code,
            "java_code": java_code,
            "extracted_rules": req.extracted_rules or [],
            "findings": req.findings or [],
            "test_errors": req.test_errors or "",
            "attempt_count": req.attempt_count,
        },
    )


@router.post("/pipeline/parallel", response_model=UnifiedResponse)
@router.post("/agents/parallel", response_model=UnifiedResponse)
async def parallel_agents_endpoint(req: StageRequest) -> UnifiedResponse:
    """Execute independent agents concurrently with asyncio.gather and per-agent budgets."""
    cobol_code = _optional_cobol_source(req)
    java_code = req.java_code or ""
    if not cobol_code.strip() and not java_code.strip():
        return UnifiedResponse(
            success=False,
            stage="parallel",
            status="failed",
            errors=["Provide cobol_code, file_name, or java_code to run parallel agents."],
        )

    tasks: List[Tuple[str, Any, Tuple[Any, ...], Dict[str, Any]]] = []

    if java_code.strip():
        tasks.append(
            (
                "review",
                run_review,
                (),
                {
                    "cobol_code": cobol_code,
                    "extracted_rules": req.extracted_rules,
                    "java_code": java_code,
                    "cache_payload": {
                        "cobol_code": cobol_code,
                        "extracted_rules": req.extracted_rules or [],
                        "java_code": java_code,
                    },
                },
            )
        )
        tasks.append(
            (
                "static_analysis",
                _run_static_analysis_sync,
                (),
                {
                    "cobol_code": cobol_code,
                    "java_code": java_code,
                },
            )
        )
    else:
        tasks.append(
            (
                "migration",
                run_migration,
                (),
                {
                    "cobol_code": cobol_code,
                    "extracted_rules": req.extracted_rules,
                    "cache_payload": {
                        "cobol_code": cobol_code,
                        "extracted_rules": req.extracted_rules or [],
                    },
                },
            )
        )
        tasks.append(
            (
                "static_analysis",
                _run_static_analysis_sync,
                (),
                {
                    "cobol_code": cobol_code,
                    "java_code": "",
                },
            )
        )

    summary = await run_parallel_agents(tasks)
    traceability: List[TraceabilityItem] = []
    for agent_info in summary["agents"].values():
        if agent_info.get("traceability"):
            traceability = [TraceabilityItem(**t) for t in agent_info["traceability"]]
            break

    return UnifiedResponse(
        success=summary["success"],
        stage="parallel",
        status=summary["status"],
        data={
            "total_elapsed_ms": summary["total_elapsed_ms"],
            "agents": summary["agents"],
        },
        errors=summary["errors"],
        warnings=summary["warnings"],
        traceability=traceability,
    )


@router.post("/agents/run-all", response_model=UnifiedResponse)
async def run_all_endpoint(req: StageRequest) -> UnifiedResponse:
    """Run Migrate -> Review -> Conditional Repair -> Review pipeline with budgets."""
    cobol_code, error_msg = _resolve_cobol_source(req)
    if error_msg:
        return UnifiedResponse(
            success=False,
            stage="pipeline",
            status="failed",
            errors=[error_msg],
        )

    mig_res = await run_agent_with_budget(
        "migration",
        run_migration,
        cobol_code=cobol_code,
        extracted_rules=req.extracted_rules,
        cache_payload={
            "cobol_code": cobol_code,
            "extracted_rules": req.extracted_rules or [],
        },
    )
    if not mig_res.success:
        return UnifiedResponse(
            success=False,
            stage="pipeline",
            status="failed",
            errors=mig_res.errors,
            data={"java_code": ""},
        )

    java_code = str(mig_res.data.get("java_code", ""))
    traceability = list(mig_res.traceability)
    repair_history: List[Dict[str, Any]] = []
    attempt_count = 0

    rev_res = await run_agent_with_budget(
        "review",
        run_review,
        cobol_code=cobol_code,
        extracted_rules=req.extracted_rules,
        java_code=java_code,
        cache_payload={
            "cobol_code": cobol_code,
            "extracted_rules": req.extracted_rules or [],
            "java_code": java_code,
        },
    )
    findings = list(rev_res.data.get("findings", []))
    review_summary = str(rev_res.data.get("summary", ""))
    status = rev_res.status

    while attempt_count < MAX_ATTEMPTS and any(
        isinstance(f, dict) and str(f.get("severity", "")).strip().upper() == "CRITICAL"
        for f in findings
    ):
        rep_res = await run_agent_with_budget(
            "repair",
            run_repair,
            cobol_code=cobol_code,
            java_code=java_code,
            extracted_rules=req.extracted_rules,
            findings=findings,
            attempt_count=attempt_count,
            cache_payload={
                "cobol_code": cobol_code,
                "java_code": java_code,
                "extracted_rules": req.extracted_rules or [],
                "findings": findings,
                "attempt_count": attempt_count,
            },
        )
        if not rep_res.success:
            status = "failed"
            break
        attempt_count = int(rep_res.data.get("attempt_count", attempt_count + 1))
        java_code = str(rep_res.data.get("java_code", "")) or java_code
        if rep_res.traceability:
            traceability = list(rep_res.traceability)
        repair_history.append(
            {
                "attempt": attempt_count,
                "notes": rep_res.data.get("repair_note", "Applied targeted patch"),
            }
        )

        rev_res = await run_agent_with_budget(
            "review",
            run_review,
            cobol_code=cobol_code,
            extracted_rules=req.extracted_rules,
            java_code=java_code,
            cache_payload={
                "cobol_code": cobol_code,
                "extracted_rules": req.extracted_rules or [],
                "java_code": java_code,
            },
        )
        findings = list(rev_res.data.get("findings", []))
        review_summary = str(rev_res.data.get("summary", ""))
        status = rev_res.status

    return UnifiedResponse(
        success=status != "failed",
        stage="pipeline",
        status=status,
        data={
            "java_code": java_code,
            "review_summary": review_summary,
            "findings": findings,
            "attempt_count": attempt_count,
            "repair_history": repair_history,
        },
        warnings=list(mig_res.warnings),
        errors=list(rev_res.errors) if not rev_res.success else [],
        traceability=traceability,
    )
