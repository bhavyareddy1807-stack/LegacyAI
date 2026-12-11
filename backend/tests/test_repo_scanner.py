"""Tests for backend.analysis.repo_scanner."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.analysis.repo_scanner import scan_repository


SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


class TestRepoScanner(unittest.TestCase):
    """Tests for COBOL repository discovery."""

    def test_scan_valid_repository_finds_sample_files(self) -> None:
        result = scan_repository(str(SAMPLES_DIR))

        self.assertTrue(result["success"])
        self.assertIn("loan_calculator.cbl", result["cobol_files"])
        self.assertGreaterEqual(result["total_files"], 1)
        self.assertEqual(result["errors"], [])

    def test_scan_repository_recursive_and_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "prog1.cbl").write_text("", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / "prog2.cob").write_text("", encoding="utf-8")
            (root / "sub" / "prog3.cobol").write_text("", encoding="utf-8")
            (root / "sub" / "notes.txt").write_text("", encoding="utf-8")

            result = scan_repository(str(root))

            self.assertTrue(result["success"])
            self.assertEqual(result["total_files"], 3)
            self.assertEqual(
                result["cobol_files"],
                [
                    "prog1.cbl",
                    str(Path("sub") / "prog2.cob"),
                    str(Path("sub") / "prog3.cobol"),
                ],
            )
            self.assertEqual(result["errors"], [])

    def test_scan_nonexistent_repository_returns_error(self) -> None:
        result = scan_repository("samples/nonexistent_repo_dir")

        self.assertFalse(result["success"])
        self.assertEqual(result["cobol_files"], [])
        self.assertEqual(result["total_files"], 0)
        self.assertTrue(result["errors"])

    def test_scan_file_instead_of_directory_returns_error(self) -> None:
        sample_file = SAMPLES_DIR / "loan_calculator.cbl"
        result = scan_repository(str(sample_file))

        self.assertFalse(result["success"])
        self.assertEqual(result["cobol_files"], [])
        self.assertEqual(result["total_files"], 0)
        self.assertTrue(result["errors"])


if __name__ == "__main__":
    unittest.main()
