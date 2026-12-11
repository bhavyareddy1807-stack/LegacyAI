
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TraceabilityItem(BaseModel):
    cobol_paragraph: str
    cobol_lines: List[int] = Field(default_factory=list)
    java_method: Optional[str] = None
    java_lines: Optional[List[int]] = None
    rule_summary: str


class StageRequest(BaseModel):
    repo_path: str = "../samples"
    file_name: str = "loan_calculator.cbl"


class UnifiedResponse(BaseModel):
    success: bool
    stage: str
    status: str
    data: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    traceability: List[TraceabilityItem] = Field(default_factory=list)
