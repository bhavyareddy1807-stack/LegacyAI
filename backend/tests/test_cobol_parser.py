"""Tests for backend.analysis.cobol_parser."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.analysis.cobol_parser import parse_cobol_file, parse_cobol_source


SAMPLE_FILE = (
    Path(__file__).resolve().parents[2] / "samples" / "loan_calculator.cbl"
)


class TestCobolParser(unittest.TestCase):
    """Tests for COBOL source and file parsing."""

    def test_parse_loan_calculator_sample(self) -> None:
        result = parse_cobol_file(str(SAMPLE_FILE))

        self.assertTrue(result["success"])
        self.assertEqual(result["program_id"], "LOAN-CALCULATOR")
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(len(result["variables"]), 10)
        self.assertEqual(
            [v["java_type"] for v in result["variables"]],
            [
                "int",
                "BigDecimal",
                "int",
                "BigDecimal",
                "BigDecimal",
                "BigDecimal",
                "BigDecimal",
                "BigDecimal",
                "String",
                "BigDecimal",
            ],
        )
        self.assertEqual(
            [(p["name"], p["start_line"], p["end_line"]) for p in result["paragraphs"]],
            [
                ("MAIN-PROCESS", 19, 26),
                ("CALCULATE-INTEREST", 28, 42),
                ("CALCULATE-SURCHARGE", 44, 50),
            ],
        )
        self.assertEqual(
            result["dependencies"],
            {
                "MAIN-PROCESS": ["CALCULATE-INTEREST", "CALCULATE-SURCHARGE"],
                "CALCULATE-INTEREST": [],
                "CALCULATE-SURCHARGE": [],
            },
        )

    def test_sequence_numbers_comments_and_inline_comments(self) -> None:
        source = """000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. SEQ-TEST.
000300* COMMENT LINE IN COLUMN 7
000400/ PAGE EJECT COMMENT
000500 DATA DIVISION.
000600 WORKING-STORAGE SECTION.
000700 01 WS-CODE PIC X(5). *> inline comment
000800 01 WS-AMT  PIC 9(4).
000900 PROCEDURE DIVISION.
001000 MAIN-PARA.
001100     MOVE 'ABCDE' TO WS-CODE
001200     STOP RUN.
"""
        result = parse_cobol_source(source, "seq_test.cbl")

        self.assertTrue(result["success"])
        self.assertEqual(result["program_id"], "SEQ-TEST")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(len(result["variables"]), 2)
        self.assertEqual(result["variables"][0]["line"], 7)
        self.assertEqual(result["variables"][0]["java_type"], "String")
        self.assertEqual(result["variables"][1]["line"], 8)
        self.assertEqual(result["variables"][1]["java_type"], "int")
        self.assertEqual(result["paragraphs"][0]["start_line"], 10)
        self.assertEqual(result["paragraphs"][0]["end_line"], 12)

    def test_statements_evaluate_multiply_divide_and_warnings(self) -> None:
        source = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. STMT-TEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-FLAG PIC X(1).
       01 WS-NUM  PIC 9(4).
       PROCEDURE DIVISION.
       CALC-PARA.
           EVALUATE WS-FLAG
               WHEN 'M'
                   MULTIPLY 2 BY WS-NUM
               WHEN OTHER
                   DIVIDE WS-NUM BY 2 GIVING WS-NUM
           END-EVALUATE
           FOOBAR-OP WS-NUM
           STOP RUN.
"""
        result = parse_cobol_source(source, "stmt_test.cbl")

        self.assertTrue(result["success"])
        stmt_types = [s["type"] for s in result["statements"]]
        self.assertEqual(
            stmt_types,
            [
                "EVALUATE",
                "WHEN",
                "MULTIPLY",
                "WHEN",
                "DIVIDE",
                "END-EVALUATE",
                "UNSUPPORTED",
                "STOP",
            ],
        )
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn("Line 15", result["warnings"][0])

    def test_parse_missing_file_returns_error(self) -> None:
        result = parse_cobol_file("samples/does_not_exist.cbl")
        self.assertFalse(result["success"])
        self.assertTrue(result["errors"])


if __name__ == "__main__":
    unittest.main()
