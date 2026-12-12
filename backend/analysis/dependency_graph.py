"""COBOL dependency graph builder for LegacyX AI.

Uses ``networkx.DiGraph`` to model PROCEDURE DIVISION paragraph call
relationships (PERFORM edges) and extracts variable read/write dependencies
from ``backend.analysis.cobol_parser`` (and optionally ``rule_extractor``)
outputs.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx

from backend.analysis.cobol_parser import (
    COBOL_NON_VARIABLE_KEYWORDS,
    IDENTIFIER_PATTERN,
    parse_cobol_file,
)


def _safe_int(value: Any, default: int = 0) -> int:
    """Convert a line number to int safely."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _extract_identifiers(
    text: str,
    known_variables: Set[str],
) -> List[str]:
    """Extract variable identifiers from a COBOL expression or clause."""
    if not text:
        return []
    without_strings = re.sub(r"'[^']*'|\"[^\"]*\"", " ", text)
    tokens = IDENTIFIER_PATTERN.findall(without_strings)
    found: List[str] = []
    seen: Set[str] = set()
    for tok in tokens:
        upper = tok.upper()
        if upper in COBOL_NON_VARIABLE_KEYWORDS:
            continue
        if known_variables and upper not in known_variables and "-" not in upper:
            continue
        if upper not in seen:
            seen.add(upper)
            found.append(upper)
    return found


def _extract_stmt_read_write(
    stmt: Dict[str, Any],
    known_variables: Set[str],
) -> Tuple[List[str], List[str]]:
    """Determine variables read and written by a single COBOL statement."""
    stmt_type = str(stmt.get("type") or "").upper()
    stmt_vars = [
        str(v).upper()
        for v in (stmt.get("variables") or [])
        if isinstance(v, str)
    ]
    raw = str(stmt.get("raw") or "")

    reads: List[str] = []
    writes: List[str] = []

    if stmt_type == "COMPUTE":
        target = stmt.get("target")
        if isinstance(target, str) and target.strip():
            writes.append(target.strip().upper())
        expr = stmt.get("expression")
        if isinstance(expr, str) and expr.strip():
            reads.extend(_extract_identifiers(expr, known_variables))
        else:
            for v in stmt_vars:
                if v not in writes:
                    reads.append(v)

    elif stmt_type == "MOVE":
        targets = [
            str(t).upper()
            for t in (stmt.get("targets") or [])
            if isinstance(t, str) and t.strip()
        ]
        writes.extend(targets)
        source = stmt.get("source")
        if isinstance(source, str) and source.strip():
            reads.extend(_extract_identifiers(source, known_variables))
        else:
            for v in stmt_vars:
                if v not in writes:
                    reads.append(v)

    elif stmt_type == "ACCEPT":
        writes.extend(stmt_vars)

    elif stmt_type in {"DISPLAY", "IF", "EVALUATE", "WHEN"}:
        reads.extend(stmt_vars)

    elif stmt_type in {"MULTIPLY", "DIVIDE", "ADD", "SUBTRACT"}:
        giving = stmt.get("giving")
        if isinstance(giving, str) and giving.strip():
            giving_upper = giving.strip().upper()
            writes.append(giving_upper)
            for v in stmt_vars:
                if v != giving_upper:
                    reads.append(v)
        else:
            # Without GIVING, the target after TO/BY/FROM/INTO is read & updated
            target_match = re.search(
                r"\b(?:TO|BY|FROM|INTO)\s+([A-Z0-9-]+)",
                raw,
                re.IGNORECASE,
            )
            if target_match:
                target_var = target_match.group(1).upper()
                if target_var in stmt_vars or target_var in known_variables:
                    writes.append(target_var)
                    reads.append(target_var)
                for v in stmt_vars:
                    if v != target_var:
                        reads.append(v)
            else:
                reads.extend(stmt_vars)

    elif stmt_type == "INITIALIZE":
        writes.extend(stmt_vars)

    elif stmt_type == "SET":
        to_match = re.match(r"^SET\s+(.+?)\s+TO\s+(.+)$", raw, re.IGNORECASE)
        if to_match:
            writes.extend(_extract_identifiers(to_match.group(1), known_variables))
            reads.extend(_extract_identifiers(to_match.group(2), known_variables))
        else:
            reads.extend(stmt_vars)

    else:
        reads.extend(stmt_vars)

    # Deduplicate while preserving order
    unique_reads = list(dict.fromkeys(reads))
    unique_writes = list(dict.fromkeys(writes))
    return unique_reads, unique_writes


def build_dependency_graph(
    parsed_cobol: Dict[str, Any],
    extracted_rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a COBOL paragraph and variable dependency graph using NetworkX.

    Args:
        parsed_cobol: Output dictionary from ``parse_cobol_file`` or
            ``parse_cobol_source``.
        extracted_rules: Optional output dictionary from ``extract_rules`` to
            attach rule IDs to paragraph nodes.

    Returns:
        JSON-serializable dictionary containing ``nodes``, ``edges``,
        ``relationships``, ``variable_dependencies``, ``unresolved_calls``,
        ``warnings``, and ``errors``.
    """
    if not isinstance(parsed_cobol, dict):
        return {
            "success": False,
            "file_path": None,
            "file_name": None,
            "program_id": None,
            "nodes": [],
            "edges": [],
            "adjacency": {},
            "relationships": {
                "entry_paragraphs": [],
                "leaf_paragraphs": [],
                "cycles": [],
                "topological_order": [],
            },
            "variable_dependencies": {
                "by_paragraph": {},
                "by_variable": {},
            },
            "unresolved_calls": [],
            "total_nodes": 0,
            "total_edges": 0,
            "warnings": [],
            "errors": ["Invalid parser output: expected a dictionary."],
        }

    file_path = parsed_cobol.get("file_path")
    file_name = parsed_cobol.get("file_name")
    program_id = parsed_cobol.get("program_id")
    warnings: List[str] = list(parsed_cobol.get("warnings") or [])

    if parsed_cobol.get("success") is False:
        return {
            "success": False,
            "file_path": file_path,
            "file_name": file_name,
            "program_id": program_id,
            "nodes": [],
            "edges": [],
            "adjacency": {},
            "relationships": {
                "entry_paragraphs": [],
                "leaf_paragraphs": [],
                "cycles": [],
                "topological_order": [],
            },
            "variable_dependencies": {
                "by_paragraph": {},
                "by_variable": {},
            },
            "unresolved_calls": [],
            "total_nodes": 0,
            "total_edges": 0,
            "warnings": warnings,
            "errors": list(parsed_cobol.get("errors") or ["COBOL parsing failed."]),
        }

    raw_paragraphs = parsed_cobol.get("paragraphs")
    raw_statements = parsed_cobol.get("statements")
    if not isinstance(raw_paragraphs, list) or not raw_paragraphs:
        if isinstance(raw_statements, list) and raw_statements:
            start_ln = _safe_int(raw_statements[0].get("line"), 1)
            end_ln = _safe_int(raw_statements[-1].get("line"), start_ln)
            raw_paragraphs = [
                {
                    "name": "MAIN-PROCEDURE",
                    "start_line": start_ln,
                    "end_line": end_ln,
                    "statements": raw_statements,
                }
            ]
        else:
            warnings.append(
                "No PROCEDURE DIVISION paragraphs found; dependency graph is empty."
            )
            raw_paragraphs = []

    raw_variables = parsed_cobol.get("variables")
    variable_meta: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw_variables, list):
        for var in raw_variables:
            if isinstance(var, dict) and isinstance(var.get("name"), str):
                var_name = var["name"].upper()
                variable_meta[var_name] = {
                    "java_type": var.get("java_type"),
                    "pic": var.get("pic"),
                    "line": _safe_int(var.get("line"), 0),
                }
    known_variables: Set[str] = set(variable_meta.keys())

    # Map rule IDs per paragraph if rule_extractor output is provided
    rules_by_para: Dict[str, List[str]] = {}
    if isinstance(extracted_rules, dict):
        rbp = extracted_rules.get("rules_by_paragraph")
        if isinstance(rbp, dict):
            for p_name, p_rules in rbp.items():
                if isinstance(p_rules, list):
                    rules_by_para[str(p_name).upper()] = [
                        str(r.get("rule_id"))
                        for r in p_rules
                        if isinstance(r, dict) and r.get("rule_id")
                    ]

    graph = nx.DiGraph()
    valid_paragraphs: Set[str] = set()
    para_reads_writes: Dict[str, Dict[str, List[str]]] = {}
    var_readers_writers: Dict[str, Dict[str, List[str]]] = {}

    # 1. Add paragraph nodes
    for para in raw_paragraphs:
        if not isinstance(para, dict):
            warnings.append("Skipped malformed paragraph entry in parser output.")
            continue
        name = str(para.get("name") or "").strip().upper()
        if not name:
            warnings.append("Skipped unnamed paragraph entry in parser output.")
            continue

        start_line = _safe_int(para.get("start_line"), 0)
        end_line = _safe_int(para.get("end_line"), start_line)
        stmts = para.get("statements")
        stmt_list = stmts if isinstance(stmts, list) else []

        valid_paragraphs.add(name)
        graph.add_node(
            name,
            type="paragraph",
            label=name,
            start_line=start_line,
            end_line=end_line,
            statement_count=len(stmt_list),
            rule_ids=rules_by_para.get(name, []),
        )

    # 2. Add PERFORM edges and extract variable read/write dependencies
    unresolved_calls: List[Dict[str, Any]] = []
    edge_lines: Dict[Tuple[str, str], List[int]] = {}

    for para in raw_paragraphs:
        if not isinstance(para, dict):
            continue
        caller = str(para.get("name") or "").strip().upper()
        if caller not in valid_paragraphs:
            continue

        reads_acc: List[str] = []
        writes_acc: List[str] = []

        stmts = para.get("statements")
        if isinstance(stmts, list) and stmts:
            for stmt in stmts:
                if not isinstance(stmt, dict):
                    continue
                stmt_type = str(stmt.get("type") or "").upper()
                stmt_line = _safe_int(stmt.get("start_line") or stmt.get("line"), 0)

                if stmt_type == "PERFORM" and isinstance(stmt.get("target"), str):
                    target = stmt["target"].strip().upper()
                    if target in valid_paragraphs:
                        edge_lines.setdefault((caller, target), []).append(stmt_line)
                    else:
                        warnings.append(
                            f"Line {stmt_line}: PERFORM target '{target}' in paragraph "
                            f"'{caller}' is not defined in PROCEDURE DIVISION."
                        )
                        unresolved_calls.append(
                            {
                                "caller": caller,
                                "target": target,
                                "line": stmt_line,
                            }
                        )

                stmt_reads, stmt_writes = _extract_stmt_read_write(
                    stmt, known_variables
                )
                for v in stmt_reads:
                    if v not in reads_acc:
                        reads_acc.append(v)
                    entry = var_readers_writers.setdefault(
                        v, {"read_by": [], "written_by": []}
                    )
                    if caller not in entry["read_by"]:
                        entry["read_by"].append(caller)

                for v in stmt_writes:
                    if v not in writes_acc:
                        writes_acc.append(v)
                    entry = var_readers_writers.setdefault(
                        v, {"read_by": [], "written_by": []}
                    )
                    if caller not in entry["written_by"]:
                        entry["written_by"].append(caller)
        else:
            # Fallback to parser's 'calls' list if statements are absent
            for target_raw in para.get("calls") or []:
                if not isinstance(target_raw, str):
                    continue
                target = target_raw.strip().upper()
                if target in valid_paragraphs:
                    edge_lines.setdefault((caller, target), [])
                else:
                    warnings.append(
                        f"PERFORM target '{target}' in paragraph '{caller}' "
                        "is not defined in PROCEDURE DIVISION."
                    )
                    unresolved_calls.append(
                        {
                            "caller": caller,
                            "target": target,
                            "line": _safe_int(para.get("start_line"), 0),
                        }
                    )

        para_reads_writes[caller] = {
            "reads": reads_acc,
            "writes": writes_acc,
        }

    # Also incorporate parser's top-level dependencies map if any edges were missed
    top_deps = parsed_cobol.get("dependencies")
    if isinstance(top_deps, dict):
        for caller_raw, targets in top_deps.items():
            caller = str(caller_raw).strip().upper()
            if caller not in valid_paragraphs or not isinstance(targets, list):
                continue
            for target_raw in targets:
                target = str(target_raw).strip().upper()
                if target in valid_paragraphs and (caller, target) not in edge_lines:
                    edge_lines[(caller, target)] = []

    for (caller, target), lines in edge_lines.items():
        clean_lines = sorted({ln for ln in lines if ln > 0})
        graph.add_edge(
            caller,
            target,
            type="PERFORM",
            lines=clean_lines,
            count=max(len(lines), 1),
        )

    # 3. Serialize nodes, edges, and NetworkX structural relationships
    nodes: List[Dict[str, Any]] = []
    adjacency: Dict[str, List[str]] = {}
    for node_id, attrs in graph.nodes(data=True):
        successors = list(graph.successors(node_id))
        predecessors = list(graph.predecessors(node_id))
        adjacency[node_id] = successors
        rw = para_reads_writes.get(node_id, {"reads": [], "writes": []})
        nodes.append(
            {
                "id": node_id,
                "type": attrs.get("type", "paragraph"),
                "label": attrs.get("label", node_id),
                "start_line": attrs.get("start_line", 0),
                "end_line": attrs.get("end_line", 0),
                "statement_count": attrs.get("statement_count", 0),
                "calls": successors,
                "called_by": predecessors,
                "in_degree": graph.in_degree(node_id),
                "out_degree": graph.out_degree(node_id),
                "reads": rw["reads"],
                "writes": rw["writes"],
                "rule_ids": attrs.get("rule_ids", []),
            }
        )

    edges: List[Dict[str, Any]] = []
    for source, target, attrs in graph.edges(data=True):
        edges.append(
            {
                "source": source,
                "target": target,
                "type": attrs.get("type", "PERFORM"),
                "lines": attrs.get("lines", []),
                "count": attrs.get("count", 1),
            }
        )

    entry_paragraphs = [n for n in graph.nodes() if graph.in_degree(n) == 0]
    leaf_paragraphs = [n for n in graph.nodes() if graph.out_degree(n) == 0]
    cycles = list(nx.simple_cycles(graph))
    topological_order = (
        list(nx.topological_sort(graph))
        if nx.is_directed_acyclic_graph(graph)
        else []
    )

    by_variable: Dict[str, Dict[str, Any]] = {}
    for var_name, rw_info in sorted(var_readers_writers.items()):
        meta = variable_meta.get(var_name, {})
        by_variable[var_name] = {
            "read_by": rw_info["read_by"],
            "written_by": rw_info["written_by"],
            "java_type": meta.get("java_type"),
            "pic": meta.get("pic"),
            "line": meta.get("line"),
        }

    return {
        "success": True,
        "file_path": file_path,
        "file_name": file_name,
        "program_id": program_id,
        "nodes": nodes,
        "edges": edges,
        "adjacency": adjacency,
        "relationships": {
            "entry_paragraphs": entry_paragraphs,
            "leaf_paragraphs": leaf_paragraphs,
            "cycles": cycles,
            "topological_order": topological_order,
        },
        "variable_dependencies": {
            "by_paragraph": para_reads_writes,
            "by_variable": by_variable,
        },
        "unresolved_calls": unresolved_calls,
        "total_nodes": graph.number_of_nodes(),
        "total_edges": graph.number_of_edges(),
        "warnings": warnings,
        "errors": [],
    }


def build_dependency_graph_from_file(file_path: str) -> Dict[str, Any]:
    """Parse a COBOL file and build its dependency graph.

    Args:
        file_path: Path to the COBOL source file.

    Returns:
        JSON-serializable dependency graph dictionary.
    """
    parsed = parse_cobol_file(file_path)
    return build_dependency_graph(parsed)
