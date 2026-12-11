"""Unit tests for backend.analysis.rule_extractor."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.analysis.cobol_parser import parse_cobol_file, parse_cobol_source
from backend.analysis.rule_extractor import extract_rules, extract_rules_from_file


SAMPLE_FILE = (
    Path(__file__).resolve().parents[2] / "samples" / "loan_calculator.cbl"
)


class TestRuleExtractor(unittest.TestCase):
    """Tests covering rule extraction and traceability."""

    def test_extract_rules_from_loan_calculator(self) -> None:
        parsed = parse_cobol_file(str(SAMPLE_FILE))
        result = extract_rules(parsed)

        self.assertTrue(result["success"])
        self.assertEqual(result["program_id"], "LOAN-CALCULATOR")
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertGreater(result["total_rules"], 0)

        # Verify PERFORM calls in MAIN-PROCESS
        main_rules = result["rules_by_paragraph"]["MAIN-PROCESS"]
        self.assertEqual(len(main_rules), 2)
        self.assertEqual(main_rules[0]["statement_type"], "PERFORM")
        self.assertEqual(main_rules[0]["line"], 23)
        self.assertEqual(main_rules[0]["details"]["target"], "CALCULATE-INTEREST")
        self.assertEqual(main_rules[1]["line"], 24)
        self.assertEqual(main_rules[1]["details"]["target"], "CALCULATE-SURCHARGE")

        # Verify IF / ELSE / MOVE / COMPUTE in CALCULATE-INTEREST
        interest_rules = result["rules_by_paragraph"]["CALCULATE-INTEREST"]
        stmt_types = [r["statement_type"] for r in interest_rules]
        self.assertEqual(
            stmt_types,
            ["IF", "MOVE", "ELSE", "IF", "MOVE", "ELSE", "MOVE", "COMPUTE", "COMPUTE", "MOVE"],
        )

        # Verify multi-line COMPUTE preserves exact start/end line range
        first_compute = next(
            r for r in interest_rules if r["statement_type"] == "COMPUTE"
        )
        self.assertEqual(first_compute["start_line"], 38)
        self.assertEqual(first_compute["end_line"], 39)
        self.assertEqual(first_compute["cobol_lines"], [38, 39])
        self.assertTrue(first_compute["details"]["rounded"])
        self.assertEqual(first_compute["details"]["target"], "WS-MONTHLY-INTEREST")

        # Verify traceability items align with extracted rules
        self.assertEqual(len(result["traceability"]), result["total_rules"])
        self.assertEqual(
            result["traceability"][0]["cobol_paragraph"],
            "MAIN-PROCESS",
        )
        self.assertEqual(result["traceability"][0]["cobol_lines"], [23])

    def test_extract_evaluate_multiply_divide_and_unsupported(self) -> None:
        source = """000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. CALC-RULES.
000300 DATA DIVISION.
000400 WORKING-STORAGE SECTION.
000500 01 WS-MODE PIC X(1).
000600 01 WS-A PIC 9(3).
000700 01 WS-B PIC 9(3).
000800 PROCEDURE DIVISION.
000900 APPLY-OPS.
001000     EVALUATE WS-MODE
001100         WHEN 'M'
001200             MULTIPLY WS-A BY WS-B GIVING WS-B
001300         WHEN OTHER
001400             DIVIDE WS-B BY 2 GIVING WS-A REMAINDER WS-B
001500     END-EVALUATE
001600     UNKNOWN-VERB WS-A
001700     STOP RUN.
"""
        parsed = parse_cobol_source(source, "calc_rules.cbl")
        result = extract_rules(parsed)

        self.assertTrue(result["success"])
        types = [r["statement_type"] for r in result["rules"]]
        self.assertEqual(
            types,
            ["EVALUATE", "WHEN", "MULTIPLY", "WHEN", "DIVIDE"],
        )

        when_rule = result["rules"][1]
        self.assertEqual(when_rule["details"]["subject"], "WS-MODE")
        self.assertEqual(when_rule["details"]["condition"], "'M'")
        self.assertEqual(when_rule["line"], 11)

        mult_rule = result["rules"][2]
        self.assertEqual(mult_rule["category"], "arithmetic")
        self.assertEqual(mult_rule["details"]["giving"], "WS-B")
        self.assertEqual(mult_rule["line"], 12)

        div_rule = result["rules"][4]
        self.assertEqual(div_rule["category"], "arithmetic")
        self.assertEqual(div_rule["details"]["giving"], "WS-A")
        self.assertEqual(div_rule["details"]["remainder"], "WS-B")
        self.assertEqual(div_rule["line"], 14)

        self.assertTrue(any("Line 16" in w for w in result["warnings"]))

    def test_handles_missing_fields_and_invalid_inputs_gracefully(self) -> None:
        bad_input = extract_rules(None)  # type: ignore[arg-type]
        self.assertFalse(bad_input["success"])
        self.assertTrue(bad_input["errors"])

        empty_parsed = extract_rules({"success": True})
        self.assertTrue(empty_parsed["success"])
        self.assertEqual(empty_parsed["total_rules"], 0)
        self.assertTrue(empty_parsed["warnings"])

        missing_file = extract_rules_from_file("samples/nonexistent.cbl")
        self.assertFalse(missing_file["success"])
        self.assertTrue(missing_file["errors"])


if __name__ == "__main__":
    unittest.main()
