"""Shared Pydantic v2 request and response schemas for LegacyX-AI backend."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class StageRequest(BaseModel):
    """Unified input payload passed to pipeline stage endpoints."""

    repo_path: str = "../samples"
    file_name: str = "loan_calculator.cbl"
    cobol_code: Optional[str] = None
    extracted_rules: Optional[List[dict]] = None
    java_code: Optional[str] = None
    findings: Optional[List[dict]] = None
    test_errors: Optional[str] = None
    attempt_count: int = 0


class TraceabilityItem(BaseModel):
    """Maps a COBOL paragraph and line range to its migrated Java method and lines."""

    cobol_paragraph: str
    cobol_lines: List[int] = Field(default_factory=list)
    java_method: Optional[str] = None
    java_lines: Optional[List[int]] = None
    rule_summary: str


class UnifiedResponse(BaseModel):
    """Standard API envelope returned by all backend stage endpoints."""

    success: bool
    stage: str
    status: str
    data: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    traceability: List[TraceabilityItem] = Field(default_factory=list)
