import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { CodeDiffViewer } from '../components/workspace/CodeDiffViewer';
import { BusinessRules } from '../components/workspace/BusinessRules';

function makeLines(prefix, count, overrides = {}) {
  return Array.from({ length: count }, (_, idx) => {
    const lineNum = idx + 1;
    return overrides[lineNum] ?? `${prefix} LINE ${lineNum}`;
  }).join('\n');
}

function TraceabilityHarness() {
  const [activeTrace, setActiveTrace] = useState({
    cobolLines: null,
    javaLines: null,
    ruleId: null,
    label: null,
  });

  const cobolCode = makeLines('COBOL', 32, {
    20: '       CALC-RATE.',
    21: '           IF WS-CREDIT-SCORE >= 750',
    22: '               MOVE 0.0450 TO WS-ANNUAL-RATE',
    28: '           END-IF.',
  });

  const javaCode = makeLines('// Java', 26, {
    14: '    public static BigDecimal calculateRate(int creditScore) {',
    15: '        if (creditScore >= 750) return new BigDecimal("0.0450");',
    23: '    }',
  });

  const traceability = [
    {
      cobol_paragraph: 'CALC-RATE',
      cobol_lines: [20, 28],
      java_method: 'calculateRate',
      java_lines: [14, 23],
      rule_id: 'R1',
      rule_summary: 'Credit score tier rate assignment',
    },
  ];

  const rules = [
    {
      id: 'R1',
      paragraph: 'CALC-RATE',
      cobol_lines: [20, 28],
      description: 'Credit score >= 750 receives 4.5% rate.',
      risk: 'LOW',
    },
  ];

  return (
    <div>
      <CodeDiffViewer
        cobolCode={cobolCode}
        javaCode={javaCode}
        traceability={traceability}
        activeTrace={activeTrace}
        onSelectTrace={setActiveTrace}
      />
      <BusinessRules
        rules={rules}
        risks={[]}
        traceability={traceability}
        activeTrace={activeTrace}
        onSelectTrace={setActiveTrace}
      />
    </div>
  );
}

describe('CodeDiffViewer click-to-highlight traceability', () => {
  it('highlights COBOL line 20 and Java line 14 simultaneously when clicking rule or traceability item', () => {
    render(<TraceabilityHarness />);

    const cobolLine20 = screen.getByTestId('cobol-line-20');
    const javaLine14 = screen.getByTestId('java-line-14');

    expect(cobolLine20).not.toHaveClass('bg-blue-500/20');
    expect(javaLine14).not.toHaveClass('bg-blue-500/20');

    // Click rule button R1
    fireEvent.click(screen.getByTestId('rule-card-R1'));

    expect(cobolLine20).toHaveClass('bg-blue-500/20');
    expect(javaLine14).toHaveClass('bg-blue-500/20');

    // Clear and click traceability pill
    fireEvent.click(screen.getByRole('button', { name: /clear highlight/i }));
    expect(cobolLine20).not.toHaveClass('bg-blue-500/20');

    fireEvent.click(screen.getByRole('button', { name: 'CALC-RATE → calculateRate()' }));
    expect(cobolLine20).toHaveClass('bg-blue-500/20');
    expect(javaLine14).toHaveClass('bg-blue-500/20');
  });
});
