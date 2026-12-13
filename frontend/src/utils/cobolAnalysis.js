const UNSUPPORTED_RULES = [
  {
    pattern: /\bEXEC\s+SQL\b/i,
    construct: 'EXEC SQL',
    reason: 'Embedded SQL statements require manual JDBC / Spring Data repository mapping.',
    suggestion: 'Extract SQL cursor/query into a Spring Data JPA or JdbcTemplate repository method.',
    severity: 'WARNING',
  },
  {
    pattern: /\bEXEC\s+CICS\b/i,
    construct: 'EXEC CICS',
    reason: 'CICS transaction and COMMAREA calls depend on mainframe middleware.',
    suggestion: 'Replace CICS SEND/RECEIVE/LINK calls with REST controller endpoints and DTOs.',
    severity: 'CRITICAL',
  },
  {
    pattern: /\bGO\s+TO\b/i,
    construct: 'GO TO',
    reason: 'Unstructured GO TO jumps cannot always be mapped 1:1 to structured Java control flow.',
    suggestion: 'Refactor paragraph jumps into structured while/if blocks or helper method calls.',
    severity: 'WARNING',
  },
  {
    pattern: /\bALTER\b/i,
    construct: 'ALTER',
    reason: 'Dynamic self-modifying paragraph targets via ALTER are unsupported in Java.',
    suggestion: 'Replace ALTER branching with an explicit state enum or strategy dispatch.',
    severity: 'CRITICAL',
  },
  {
    pattern: /\bREDEFINES\b/i,
    construct: 'REDEFINES',
    reason: 'Overlaid memory layouts via REDEFINES have no direct equivalent in type-safe Java.',
    suggestion: 'Model each variant as a distinct typed field or sealed Java interface.',
    severity: 'WARNING',
  },
  {
    pattern: /\bCOMP-3\b/i,
    construct: 'COMP-3 Packed Decimal',
    reason: 'Packed decimal storage requires explicit scale and rounding mode preservation.',
    suggestion: 'Use java.math.BigDecimal with explicit scale and RoundingMode.HALF_UP.',
    severity: 'INFO',
  },
  {
    pattern: /\bOCCURS\s+\d+\s+TO\s+\d+\s+TIMES\s+DEPENDING\s+ON\b/i,
    construct: 'OCCURS DEPENDING ON',
    reason: 'Variable-length COBOL tables require dynamic list bounds checks in Java.',
    suggestion: 'Map to java.util.List<T> with explicit size validation against the control field.',
    severity: 'WARNING',
  },
];

/**
 * Deterministic static scan of COBOL source code for unsupported or high-risk constructs.
 */
export function detectUnsupportedCobolConstructs(cobolCode) {
  if (!cobolCode || typeof cobolCode !== 'string') return [];

  const lines = cobolCode.split('\n');
  const findings = [];

  lines.forEach((rawLine, index) => {
    const trimmed = rawLine.trim();
    if (!trimmed || trimmed.startsWith('*')) return;

    for (const rule of UNSUPPORTED_RULES) {
      if (rule.pattern.test(rawLine)) {
        findings.push({
          id: `US-${index + 1}-${rule.construct.replace(/\s+/g, '-')}`,
          construct: rule.construct,
          line: index + 1,
          statement: trimmed,
          reason: rule.reason,
          suggestion: rule.suggestion,
          severity: rule.severity,
        });
      }
    }
  });

  return findings;
}

/**
 * Generates deterministic multiple-input test case templates (normal, boundary, zero, negative, max)
 * tailored to the COBOL program's detected WORKING-STORAGE fields or generic fallback.
 */
export function generateDefaultTestCases(cobolCode = '') {
  const upper = String(cobolCode || '').toUpperCase();

  if (upper.includes('WS-CREDIT-SCORE') || upper.includes('WS-LOAN-AMOUNT')) {
    return [
      { case_id: 'TC-01', category: 'Normal', label: 'Standard Borrower', input: '720, 40000.00, 15' },
      { case_id: 'TC-02', category: 'Boundary', label: 'Prime Threshold 750', input: '750, 50000.00, 15' },
      { case_id: 'TC-03', category: 'Zero', label: 'Zero Loan Amount', input: '700, 0.00, 10' },
      { case_id: 'TC-04', category: 'Negative', label: 'Negative Term Years', input: '680, 120000.00, -5' },
      { case_id: 'TC-05', category: 'Max/Edge', label: 'High-Value Surcharge', input: '820, 999999.99, 30' },
    ];
  }

  return [
    { case_id: 'TC-01', category: 'Normal', label: 'Normal Input Case', input: '40, 50.00' },
    { case_id: 'TC-02', category: 'Boundary', label: 'Boundary Threshold Case', input: '41, 50.00' },
    { case_id: 'TC-03', category: 'Zero', label: 'Zero Value Case', input: '0, 50.00' },
    { case_id: 'TC-04', category: 'Negative', label: 'Negative Value Case', input: '-10, 50.00' },
    { case_id: 'TC-05', category: 'Max/Edge', label: 'Maximum Edge Case', input: '999, 9999.99' },
  ];
}
