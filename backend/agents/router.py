"""FastAPI router exposing migration, review, repair, and full-pipeline endpoints."""

from __future__ import annotations

import os

from fastapi import APIRouter

from backend.agents.graph import run_full_agent_pipeline
from backend.agents.migration_node import run_migration
from backend.agents.repair_node import run_repair
from backend.agents.reviewer_node import run_review
from backend.analysis.repo_scanner import resolve_repo_path
from backend.schemas import (
    StageRequest,
    TraceabilityItem,
    UnifiedResponse,
    extract_inline_cobol,
)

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


@router.post("/migrate", response_model=UnifiedResponse)
def migrate_endpoint(req: StageRequest) -> UnifiedResponse:
    """Migrate a COBOL file or inline COBOL source into Java 21."""
    cobol_code, error_msg = _resolve_cobol_source(req)
    if error_msg:
        return UnifiedResponse(
            success=False,
            stage="migration",
            status="failed",
            errors=[error_msg],
        )

    try:
        return run_migration(
            cobol_code=cobol_code,
            extracted_rules=req.extracted_rules,
        )
    except Exception as exc:
        return UnifiedResponse(
            success=False,
            stage="migration",
            status="failed",
            errors=[f"Migration failed: {exc}"],
        )


@router.post("/review", response_model=UnifiedResponse)
def review_endpoint(req: StageRequest) -> UnifiedResponse:
    """Audit generated Java code against COBOL source and extracted rules."""
    try:
        return run_review(
            cobol_code=_optional_cobol_source(req),
            extracted_rules=req.extracted_rules,
            java_code=req.java_code or "",
        )
    except Exception as exc:
        return UnifiedResponse(
            success=False,
            stage="review",
            status="failed",
            errors=[f"Review failed: {exc}"],
        )


@router.post("/repair", response_model=UnifiedResponse)
def repair_endpoint(req: StageRequest) -> UnifiedResponse:
    """Apply a bounded targeted patch to generated Java code."""
    try:
        return run_repair(
            cobol_code=_optional_cobol_source(req),
            java_code=req.java_code or "",
            extracted_rules=req.extracted_rules,
            findings=req.findings,
            test_errors=req.test_errors or "",
            attempt_count=req.attempt_count,
        )
    except Exception as exc:
        return UnifiedResponse(
            success=False,
            stage="repair",
            status="failed",
            errors=[f"Repair failed: {exc}"],
        )


@router.post("/agents/run-all", response_model=UnifiedResponse)
def run_all_endpoint(req: StageRequest) -> UnifiedResponse:
    """Run the full LangGraph Migrate -> Review -> Conditional Repair pipeline."""
    cobol_code, error_msg = _resolve_cobol_source(req)
    if error_msg:
        return UnifiedResponse(
            success=False,
            stage="pipeline",
            status="failed",
            errors=[error_msg],
        )

    try:
        final_state = run_full_agent_pipeline(
            cobol_code=cobol_code,
            extracted_rules=req.extracted_rules,
        )
        traceability = [
            TraceabilityItem(**item) if isinstance(item, dict) else item
            for item in final_state.get("traceability", [])
        ]
        status = str(final_state.get("status", "completed"))
        return UnifiedResponse(
            success=status != "failed",
            stage="pipeline",
            status=status,
            data={
                "java_code": final_state.get("java_code", ""),
                "review_summary": final_state.get("review_summary", ""),
                "findings": final_state.get("review_findings", []),
                "attempt_count": final_state.get("attempt_count", 0),
                "repair_history": final_state.get("repair_history", []),
            },
            warnings=list(final_state.get("risk_warnings", [])),
            traceability=traceability,
        )
    except Exception as exc:
        return UnifiedResponse(
            success=False,
            stage="pipeline",
            status="failed",
            errors=[f"Pipeline execution failed: {exc}"],
        )
