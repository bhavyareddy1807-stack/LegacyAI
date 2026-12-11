"""Integration tests for FastAPI endpoints in backend.analysis.router."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.routing import APIRoute

from backend.analysis.router import analyze_cobol, discover_repository
from backend.main import app
from backend.schemas import StageRequest, UnifiedResponse


SAMPLES_DIR = str(Path(__file__).resolve().parents[2] / "samples")


class TestAnalysisAPI(unittest.TestCase):
    """Tests for /api/discover and /api/analyze endpoints and app wiring."""

    def test_routes_and_cors_registered_on_app(self) -> None:
        openapi_paths = app.openapi().get("paths", {})
        self.assertIn("/api/discover", openapi_paths)
        self.assertIn("post", openapi_paths["/api/discover"])
        self.assertIn("/api/analyze", openapi_paths)
        self.assertIn("post", openapi_paths["/api/analyze"])
        middleware_names = [m.cls.__name__ for m in app.user_middleware]
        self.assertIn("CORSMiddleware", middleware_names)

    def test_discover_valid_repository(self) -> None:
        resp = discover_repository(StageRequest(repo_path=SAMPLES_DIR))
        self.assertIsInstance(resp, UnifiedResponse)
        body = json.loads(resp.model_dump_json())

        self.assertTrue(body["success"])
        self.assertEqual(body["stage"], "discovery")
        self.assertEqual(body["status"], "completed")
        self.assertIn("loan_calculator.cbl", body["data"]["cobol_files"])
        self.assertGreaterEqual(body["data"]["total_files"], 1)
        self.assertEqual(body["errors"], [])

    def test_discover_invalid_repository_path(self) -> None:
        resp = discover_repository(
            StageRequest(repo_path="samples/does_not_exist_dir")
        )
        body = json.loads(resp.model_dump_json())

        self.assertFalse(body["success"])
        self.assertEqual(body["stage"], "discovery")
        self.assertEqual(body["status"], "failed")
        self.assertTrue(body["errors"])

    def test_discover_empty_repository_returns_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            resp = discover_repository(StageRequest(repo_path=tmp_dir))
            body = json.loads(resp.model_dump_json())

            self.assertTrue(body["success"])
            self.assertEqual(body["status"], "warning")
            self.assertEqual(body["data"]["total_files"], 0)
            self.assertTrue(body["warnings"])

    def test_analyze_loan_calculator_complete_pipeline(self) -> None:
        resp = analyze_cobol(
            StageRequest(repo_path=SAMPLES_DIR, file_name="loan_calculator.cbl")
        )
        self.assertIsInstance(resp, UnifiedResponse)
        body = json.loads(resp.model_dump_json())

        self.assertTrue(body["success"])
        self.assertEqual(body["stage"], "analysis")
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["errors"], [])

        data = body["data"]
        self.assertEqual(data["program_id"], "LOAN-CALCULATOR")
        self.assertEqual(len(data["variables"]), 10)
        self.assertEqual(len(data["paragraphs"]), 3)

        # Rules
        self.assertGreater(data["rules"]["total_rules"], 0)
        self.assertIn("MAIN-PROCESS", data["rules"]["rules_by_paragraph"])

        # Dependency graph
        self.assertEqual(data["dependency_graph"]["total_nodes"], 3)
        self.assertEqual(data["dependency_graph"]["total_edges"], 2)

        # Risk radar (COMP-3 in loan_calculator.cbl)
        self.assertEqual(data["risk_radar"]["overall_risk"], "medium")
        self.assertEqual(data["risk_radar"]["total_findings"], 1)
        self.assertEqual(
            data["risk_radar"]["findings"][0]["risk_type"],
            "COMP_3_PACKED_DECIMAL",
        )
        self.assertEqual(data["risk_radar"]["findings"][0]["line"], 16)

        # Traceability
        self.assertEqual(len(body["traceability"]), data["rules"]["total_rules"])
        self.assertEqual(body["traceability"][0]["cobol_paragraph"], "MAIN-PROCESS")
        self.assertEqual(body["traceability"][0]["cobol_lines"], [23])

    def test_analyze_missing_file_and_invalid_repo(self) -> None:
        resp_missing = analyze_cobol(
            StageRequest(repo_path=SAMPLES_DIR, file_name="missing.cbl")
        )
        body1 = json.loads(resp_missing.model_dump_json())
        self.assertFalse(body1["success"])
        self.assertEqual(body1["stage"], "analysis")
        self.assertEqual(body1["status"], "failed")
        self.assertTrue(body1["errors"])

        resp_invalid_repo = analyze_cobol(
            StageRequest(
                repo_path="samples/nonexistent_dir",
                file_name="loan_calculator.cbl",
            )
        )
        body2 = json.loads(resp_invalid_repo.model_dump_json())
        self.assertFalse(body2["success"])
        self.assertEqual(body2["status"], "failed")
        self.assertTrue(body2["errors"])


if __name__ == "__main__":
    unittest.main()
