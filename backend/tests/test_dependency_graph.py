"""Unit tests for backend.analysis.dependency_graph."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from backend.analysis.cobol_parser import parse_cobol_file, parse_cobol_source
from backend.analysis.dependency_graph import (
    build_dependency_graph,
    build_dependency_graph_from_file,
)
from backend.analysis.rule_extractor import extract_rules


SAMPLE_FILE = (
    Path(__file__).resolve().parents[2] / "samples" / "loan_calculator.cbl"
)


class TestDependencyGraph(unittest.TestCase):
    """Tests covering paragraph nodes, PERFORM edges, variable deps, and errors."""

    def test_loan_calculator_nodes_edges_and_variables(self) -> None:
        parsed = parse_cobol_file(str(SAMPLE_FILE))
        rules = extract_rules(parsed)
        graph = build_dependency_graph(parsed, rules)

        self.assertTrue(graph["success"])
        self.assertEqual(graph["program_id"], "LOAN-CALCULATOR")
        self.assertEqual(graph["errors"], [])
        self.assertEqual(graph["warnings"], [])
        self.assertEqual(graph["total_nodes"], 3)
        self.assertEqual(graph["total_edges"], 2)

        # Verify JSON serializability
        serialized = json.dumps(graph)
        self.assertIn("MAIN-PROCESS", serialized)

        nodes_by_id = {n["id"]: n for n in graph["nodes"]}
        self.assertEqual(set(nodes_by_id.keys()), {
            "MAIN-PROCESS",
            "CALCULATE-INTEREST",
            "CALCULATE-SURCHARGE",
        })
        self.assertEqual(nodes_by_id["MAIN-PROCESS"]["start_line"], 19)
        self.assertEqual(nodes_by_id["MAIN-PROCESS"]["end_line"], 26)
        self.assertEqual(nodes_by_id["MAIN-PROCESS"]["out_degree"], 2)
        self.assertEqual(nodes_by_id["CALCULATE-INTEREST"]["in_degree"], 1)
        self.assertTrue(len(nodes_by_id["MAIN-PROCESS"]["rule_ids"]) > 0)

        # Verify PERFORM edges and line numbers
        edges = {(e["source"], e["target"]): e for e in graph["edges"]}
        self.assertIn(("MAIN-PROCESS", "CALCULATE-INTEREST"), edges)
        self.assertEqual(
            edges[("MAIN-PROCESS", "CALCULATE-INTEREST")]["lines"], [23]
        )
        self.assertIn(("MAIN-PROCESS", "CALCULATE-SURCHARGE"), edges)
        self.assertEqual(
            edges[("MAIN-PROCESS", "CALCULATE-SURCHARGE")]["lines"], [24]
        )

        # Verify relationships
        self.assertEqual(graph["relationships"]["entry_paragraphs"], ["MAIN-PROCESS"])
        self.assertEqual(
            set(graph["relationships"]["leaf_paragraphs"]),
            {"CALCULATE-INTEREST", "CALCULATE-SURCHARGE"},
        )
        self.assertEqual(graph["relationships"]["cycles"], [])

        # Verify variable read/write dependencies
        by_para = graph["variable_dependencies"]["by_paragraph"]
        self.assertIn("WS-CREDIT-SCORE", by_para["MAIN-PROCESS"]["writes"])
        self.assertIn("WS-RESULT", by_para["MAIN-PROCESS"]["reads"])

        self.assertIn("WS-CREDIT-SCORE", by_para["CALCULATE-INTEREST"]["reads"])
        self.assertIn("WS-INTEREST-RATE", by_para["CALCULATE-INTEREST"]["writes"])
        self.assertIn("WS-MONTHLY-INTEREST", by_para["CALCULATE-INTEREST"]["writes"])

        self.assertIn("WS-LOAN-AMOUNT", by_para["CALCULATE-SURCHARGE"]["reads"])
        self.assertIn("WS-SURCHARGE", by_para["CALCULATE-SURCHARGE"]["writes"])
        self.assertIn("WS-RESULT", by_para["CALCULATE-SURCHARGE"]["writes"])

        by_var = graph["variable_dependencies"]["by_variable"]
        self.assertEqual(by_var["WS-INTEREST-RATE"]["java_type"], "BigDecimal")
        self.assertIn("CALCULATE-INTEREST", by_var["WS-INTEREST-RATE"]["written_by"])

    def test_unknown_perform_calls_and_cycles(self) -> None:
        source = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. CYCLE-TEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-X PIC 9(3).
       PROCEDURE DIVISION.
       PARA-A.
           PERFORM PARA-B
           PERFORM MISSING-PARA.
       PARA-B.
           PERFORM PARA-A
           MOVE 1 TO WS-X.
"""
        parsed = parse_cobol_source(source, "cycle.cbl")
        graph = build_dependency_graph(parsed)

        self.assertTrue(graph["success"])
        self.assertEqual(graph["total_nodes"], 2)
        self.assertEqual(graph["total_edges"], 2)
        self.assertEqual(len(graph["unresolved_calls"]), 1)
        self.assertEqual(graph["unresolved_calls"][0]["target"], "MISSING-PARA")
        self.assertTrue(any("MISSING-PARA" in w for w in graph["warnings"]))
        self.assertTrue(len(graph["relationships"]["cycles"]) >= 1)

    def test_empty_and_invalid_inputs(self) -> None:
        invalid = build_dependency_graph(None)  # type: ignore[arg-type]
        self.assertFalse(invalid["success"])
        self.assertTrue(invalid["errors"])

        empty_parsed = build_dependency_graph({"success": True})
        self.assertTrue(empty_parsed["success"])
        self.assertEqual(empty_parsed["total_nodes"], 0)
        self.assertEqual(empty_parsed["total_edges"], 0)
        self.assertTrue(empty_parsed["warnings"])

        missing_file = build_dependency_graph_from_file("samples/nonexistent.cbl")
        self.assertFalse(missing_file["success"])
        self.assertTrue(missing_file["errors"])


if __name__ == "__main__":
    unittest.main()
