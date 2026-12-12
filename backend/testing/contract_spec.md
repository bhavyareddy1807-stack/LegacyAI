# LegacyX AI - Frozen API Contract (Member 4 Reference)
- Endpoint 1: POST /api/test
  Request JSON: { "repo_path": "../samples", "file_name": "loan_calculator.cbl", "java_code": "<generated_java_source>" }
- Endpoint 2: POST /api/publish
  Request JSON: { "repo_owner": "...", "repo_name": "...", "branch": "migrated-java", "java_code": "...", "report_markdown": "..." }
- Frozen Response Envelope (UnifiedResponse):
  {
    "success": true,
    "stage": "testing",
    "status": "completed", // "completed" | "warning" | "failed" | "pending"
    "data": {
      "passed": 4,
      "failed": 0,
      "total": 4,
      "pass_rate": 100.0,
      "test_results": [
        { "case_id": "TC01", "label": "...", "input": "...", "cobol_out": "...", "java_out": "...", "status": "PASS", "duration_ms": 12.5 }
      ],
      "semgrep_findings": [],
      "repair_attempts": 0
    },
    "errors": [],
    "warnings": [],
    "traceability": []
  }
