"""Unit tests for backend.analysis.risk_radar."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from backend.analysis.cobol_parser import parse_cobol_source
from backend.analysis.dependency_graph import build_dependency_graph
from backend.analysis.risk_radar import (
    analyze_risks,
    analyze_risks_from_file,
    analyze_risks_from_source,
)


SAMPLE_FILE = (
    Path(__file__).resolve().parents[2] / "samples" / "loan_calculator.cbl"
)


class TestRiskRadar(unittest.TestCase):
    """Tests covering all risk constructs, clean COBOL, and invalid inputs."""

    def test_detects_all_required_risk_constructs(self) -> None:
        source = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. RISKY-PROG.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-PACKED PIC S9(7)V99 COMP-3.
       01 WS-RAW-DATE PIC X(8).
       01 WS-DATE-PARTS REDEFINES WS-RAW-DATE.
          05 WS-YEAR PIC 9(4).
          05 WS-MONTH PIC 9(2).
          05 WS-DAY PIC 9(2).
       01 WS-COUNT PIC 9(3).
       01 WS-TABLE.
          05 WS-ITEM PIC X(10) OCCURS 1 TO 50 TIMES DEPENDING ON WS-COUNT.
       PROCEDURE DIVISION.
       MAIN-PARA.
           COMPUTE WS-COUNT = WS-COUNT + 1
               ON SIZE ERROR MOVE 0 TO WS-COUNT
           IF WS-COUNT = 0
               GO TO ERR-PARA
           END-IF
           EXEC SQL SELECT 1 INTO :WS-COUNT FROM DUAL END-EXEC.
           FOOBAR-OP WS-COUNT
           STOP RUN.
       ERR-PARA.
           DISPLAY WS-COUNT.
"""
        result = analyze_risks_from_source(source, "risky.cbl")
        self.assertTrue(result["success"])
        self.assertEqual(result["overall_risk"], "high")
        self.assertEqual(result["errors"], [])

        # Verify JSON serializability
        serialized = json.dumps(result)
        self.assertIn("REDEFINES", serialized)

        by_type = {f["risk_type"]: f for f in result["findings"]}
        self.assertIn("COMP_3_PACKED_DECIMAL", by_type)
        self.assertEqual(by_type["COMP_3_PACKED_DECIMAL"]["risk_level"], "medium")
        self.assertEqual(by_type["COMP_3_PACKED_DECIMAL"]["line"], 5)

        self.assertIn("REDEFINES", by_type)
        self.assertEqual(by_type["REDEFINES"]["risk_level"], "high")
        self.assertEqual(by_type["REDEFINES"]["line"], 7)

        self.assertIn("OCCURS_DEPENDING_ON", by_type)
        self.assertEqual(by_type["OCCURS_DEPENDING_ON"]["risk_level"], "medium")
        self.assertEqual(by_type["OCCURS_DEPENDING_ON"]["line"], 13)

        self.assertIn("ON_SIZE_ERROR", by_type)
        self.assertEqual(by_type["ON_SIZE_ERROR"]["risk_level"], "medium")
        self.assertEqual(by_type["ON_SIZE_ERROR"]["line"], 17)

        self.assertIn("GOTO", by_type)
        self.assertEqual(by_type["GOTO"]["risk_level"], "high")
        self.assertEqual(by_type["GOTO"]["line"], 19)

        self.assertIn("EXEC_SQL", by_type)
        self.assertEqual(by_type["EXEC_SQL"]["risk_level"], "high")
        self.assertEqual(by_type["EXEC_SQL"]["line"], 21)

        self.assertIn("UNSUPPORTED_SYNTAX", by_type)
        self.assertEqual(by_type["UNSUPPORTED_SYNTAX"]["risk_level"], "high")
        self.assertEqual(by_type["UNSUPPORTED_SYNTAX"]["line"], 22)

        for finding in result["findings"]:
            self.assertTrue(finding["explanation"])
            self.assertTrue(finding["migration_consideration"])

    def test_loan_calculator_sample_detects_comp3(self) -> None:
        result = analyze_risks_from_file(str(SAMPLE_FILE))
        self.assertTrue(result["success"])
        self.assertEqual(result["overall_risk"], "medium")
        self.assertEqual(result["total_findings"], 1)
        self.assertEqual(result["findings"][0]["risk_type"], "COMP_3_PACKED_DECIMAL")
        self.assertEqual(result["findings"][0]["line"], 16)

    def test_cobol_file_without_risks(self) -> None:
        clean_source = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. CLEAN-PROG.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-A PIC 9(3).
       01 WS-B PIC 9(3).
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE 5 TO WS-A
           COMPUTE WS-B = WS-A * 2
           DISPLAY WS-B
           STOP RUN.
"""
        result = analyze_risks_from_source(clean_source, "clean.cbl")
        self.assertTrue(result["success"])
        self.assertEqual(result["overall_risk"], "none")
        self.assertEqual(result["total_findings"], 0)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["summary"], {"high": 0, "medium": 0, "low": 0})
        self.assertEqual(result["warnings"], [])

    def test_incorporates_dependency_graph_risks(self) -> None:
        source = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. GRAPH-RISK.
       PROCEDURE DIVISION.
       PARA-A.
           PERFORM PARA-B
           PERFORM GHOST-PARA.
       PARA-B.
           PERFORM PARA-A.
"""
        parsed = parse_cobol_source(source, "graph_risk.cbl")
        graph = build_dependency_graph(parsed)
        result = analyze_risks(parsed, dependency_graph=graph, source=source)

        types = {f["risk_type"] for f in result["findings"]}
        self.assertIn("UNRESOLVED_PERFORM", types)
        self.assertIn("CONTROL_FLOW_CYCLE", types)

    def test_invalid_and_missing_inputs(self) -> None:
        bad_parsed = analyze_risks(None)  # type: ignore[arg-type]
        self.assertFalse(bad_parsed["success"])
        self.assertTrue(bad_parsed["errors"])

        bad_source = analyze_risks_from_source(None)  # type: ignore[arg-type]
        self.assertFalse(bad_source["success"])
        self.assertTrue(bad_source["errors"])

        missing_file = analyze_risks_from_file("samples/missing_file.cbl")
        self.assertFalse(missing_file["success"])
        self.assertTrue(missing_file["errors"])


if __name__ == "__main__":
    unittest.main()
