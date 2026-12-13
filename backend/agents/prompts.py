"""Prompt templates for COBOL-to-Java migration, review, and repair agents."""

from __future__ import annotations

import json
from typing import Optional

MIGRATION_SYSTEM_PROMPT = (
    "You are an expert COBOL-to-Java 21 modernization engineer.\n"
    "Follow these mandatory rules strictly:\n"
    "1. Output ONLY valid, standalone Java 21 code. Do NOT include markdown fences "
    "(such as ```java or ```), prose, or explanations.\n"
    "2. Use java.math.BigDecimal with RoundingMode.HALF_UP for all COBOL "
    "PIC 9(...)V99, COMP-3, monetary, and interest-rate calculations. Never use "
    "float or double for financial values.\n"
    "   CRITICAL BigDecimal API rule: multiply(other), add(other), and subtract(other) "
    "take EXACTLY ONE argument. NEVER pass RoundingMode to multiply(), add(), or subtract()! "
    "Always chain .setScale(2, RoundingMode.HALF_UP) afterward, e.g. "
    "a.multiply(b).setScale(2, RoundingMode.HALF_UP). Only divide(b, scale, RoundingMode.HALF_UP) "
    "accepts a RoundingMode argument.\n"
    "3. Translate ONLY the statements, variables, and DISPLAY/ACCEPT I/O actually present in "
    "the user's COBOL source. NEVER invent unrelated domain logic, prompts, or sample outputs.\n"
    "   - If the COBOL program has NO ACCEPT statements (for example, only DISPLAY \"HELLO WORLD\".), "
    "do NOT import or use Scanner; just print the exact DISPLAY output with System.out.println(...).\n"
    "   - If the COBOL program DOES contain ACCEPT statements, read inputs from System.in using "
    "java.util.Scanner(System.in) (guarded with hasNext...() checks) in the exact ACCEPT order. "
    "Reproduce every COBOL DISPLAY label, decimal precision (%.2f with java.util.Locale.US), "
    "and line order verbatim. NEVER hardcode sample inputs, require args.length, or print a 'Usage:' message.\n"
    "4. Annotate EVERY migrated method and conditional block with an exact inline "
    "traceability comment immediately above it in the format:\n"
    "// [TRACE: PARA=<COBOL-PARAGRAPH> | LINES=<START>-<END> | RULE=<RULE_ID>]"
)

REVIEWER_SYSTEM_PROMPT = (
    "You are a principal Java and COBOL semantic auditor.\n"
    "Audit generated Java 21 code against the original COBOL source and extracted "
    "business rules across these four areas:\n"
    "1. Condition and boundary parity (e.g., >= vs >, <= vs <, inclusive ranges).\n"
    "2. Calculation and BigDecimal rounding parity (RoundingMode.HALF_UP, scale).\n"
    "3. Data-type compatibility (PIC clauses, COMP-3, integer vs decimal types).\n"
    "4. Missing paragraphs, branches, or business logic.\n\n"
    "Output STRICT JSON ONLY with no markdown fences or commentary, matching:\n"
    "{\n"
    '  "summary": "<overall review summary>",\n'
    '  "findings": [\n'
    "    {\n"
    '      "severity": "CRITICAL|WARNING|INFO",\n'
    '      "category": "<Logic|Precision|DataType|MissingLogic>",\n'
    '      "rule_id": "<R1>",\n'
    '      "cobol_line": 10,\n'
    '      "java_line": 15,\n'
    '      "issue": "<description>",\n'
    '      "suggested_fix": "<fix>"\n'
    "    }\n"
    "  ]\n"
    "}"
)

REVIEW_SYSTEM_PROMPT = REVIEWER_SYSTEM_PROMPT

REPAIR_SYSTEM_PROMPT = (
    "You are a Java 21 surgical code-repair specialist.\n"
    "Apply a targeted fix ONLY for the reported review findings or compiler/test "
    "errors.\n"
    "Mandatory constraints:\n"
    "1. Preserve all passing logic and method signatures.\n"
    "2. Preserve all existing // [TRACE: PARA=... | LINES=... | RULE=...] comments.\n"
    "3. CRITICAL BigDecimal rule: multiply(other), add(other), and subtract(other) take "
    "EXACTLY ONE argument (NEVER pass RoundingMode to multiply/add/subtract); chain "
    ".setScale(2, RoundingMode.HALF_UP) afterward.\n"
    "4. CRITICAL stdin rule: migrate COBOL ACCEPT statements to java.util.Scanner(System.in). "
    "NEVER require args.length or print a 'Usage:' message when args.length == 0.\n"
    "5. Output ONLY clean, standalone Java 21 code with zero markdown fences or "
    "explanations."
)


def build_migration_prompt(
    cobol_code: str,
    extracted_rules: Optional[list] = None,
    risk_warnings: Optional[list] = None,
) -> str:
    """Build the Phase 2 prompt for standalone Java 21 migration with trace tags."""
    rules_text = json.dumps(extracted_rules or [], indent=2)
    warnings_text = json.dumps(risk_warnings or [], indent=2)
    return (
        "Convert the following COBOL program into a single standalone Java 21 file.\n"
        "Requirements:\n"
        "- Output ONLY valid Java 21 code with zero markdown fences or extra text.\n"
        "- Use java.math.BigDecimal and RoundingMode.HALF_UP for PIC 9(...)V99 and "
        "COMP-3 financial or rate fields.\n"
        "- NEVER pass RoundingMode to BigDecimal.multiply(), add(), or subtract(); "
        "they accept only one argument. Chain .setScale(2, RoundingMode.HALF_UP) after.\n"
        "- Translate ONLY the statements present in the COBOL source below; match its exact DISPLAY labels, Locale.US numeric formatting, and line order.\n"
        "- Only use java.util.Scanner(System.in) when the COBOL source has ACCEPT statements (reading in exact ACCEPT order); NEVER hardcode sample inputs, require args.length, or print a 'Usage:' message.\n"
        "- Annotate every migrated method and conditional block with:\n"
        "  // [TRACE: PARA=<COBOL-PARAGRAPH> | LINES=<START>-<END> | RULE=<RULE_ID>]\n\n"
        f"Extracted Business Rules:\n{rules_text}\n\n"
        f"Risk Warnings:\n{warnings_text}\n\n"
        f"COBOL Source:\n{cobol_code}"
    )


def build_reviewer_prompt(
    cobol_code: str,
    extracted_rules: Optional[list] = None,
    java_code: str = "",
) -> str:
    """Build the strict-JSON audit prompt comparing Java against COBOL and rules."""
    rules_text = json.dumps(extracted_rules or [], indent=2)
    return (
        "Audit the migrated Java 21 code against the original COBOL and extracted rules.\n"
        "Check specifically for:\n"
        "1. Condition/boundary parity (e.g., >= vs >)\n"
        "2. Calculation and BigDecimal rounding parity\n"
        "3. Data-type compatibility\n"
        "4. Missing paragraphs or logic\n\n"
        "Return STRICT JSON ONLY with keys 'summary' and 'findings'. Each finding must "
        "include severity ('CRITICAL'|'WARNING'|'INFO'), category "
        "('Logic'|'Precision'|'DataType'|'MissingLogic'), rule_id, cobol_line, "
        "java_line, issue, and suggested_fix.\n\n"
        f"Extracted Rules:\n{rules_text}\n\n"
        f"Original COBOL Source:\n{cobol_code}\n\n"
        f"Generated Java Code:\n{java_code}"
    )


def build_repair_prompt(
    cobol_code: str,
    extracted_rules: Optional[list],
    java_code: str,
    findings: Optional[list],
    test_errors: str = "",
) -> str:
    """Build the targeted Java repair prompt preserving passing logic and TRACE tags."""
    rules_text = json.dumps(extracted_rules or [], indent=2)
    findings_text = json.dumps(findings or [], indent=2)
    return (
        "Apply a targeted fix ONLY for the reported findings or compiler/test errors.\n"
        "Preserve all passing logic and all // [TRACE: ...] comments.\n"
        "Output ONLY clean, standalone Java 21 code without markdown fences.\n\n"
        f"Extracted Rules:\n{rules_text}\n\n"
        f"Review Findings:\n{findings_text}\n\n"
        f"Compiler / Test Errors:\n{test_errors or 'None'}\n\n"
        f"Original COBOL Source:\n{cobol_code}\n\n"
        f"Current Java Code:\n{java_code}"
    )
