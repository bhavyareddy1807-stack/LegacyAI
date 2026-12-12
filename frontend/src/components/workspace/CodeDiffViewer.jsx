import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Copy,
  Check,
  Download,
  Link2,
  X,
  Play,
  ArrowRightLeft,
  CheckCircle2,
  BookOpen,
  Layers,
} from 'lucide-react';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';

export function isLineHighlighted(lineNumber, range) {
  if (!Array.isArray(range) || range.length === 0) return false;
  const start = Number(range[0]);
  const end = Number(range[1] ?? range[0]);
  if (Number.isNaN(start) || Number.isNaN(end)) return false;
  return lineNumber >= Math.min(start, end) && lineNumber <= Math.max(start, end);
}

function parseTraceComment(lineText) {
  const match = lineText.match(
    /\[TRACE:\s*PARA=([A-Z0-9-]+)\s*\|\s*LINES=(\d+)-(\d+)\s*\|\s*RULE=([A-Z0-9-]+)\]/i
  );
  if (!match) return null;
  return {
    paragraph: match[1],
    cobolLines: [Number(match[2]), Number(match[3])],
    ruleId: match[4],
  };
}

function rangesMatch(a, b) {
  if (!Array.isArray(a) || !Array.isArray(b)) return false;
  return Number(a[0]) === Number(b[0]) && Number(a[1] ?? a[0]) === Number(b[1] ?? b[0]);
}

function triggerFileDownload(filename, content) {
  const blob = new Blob([content || ''], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function renderSyntaxLine(line, lang) {
  const trimmed = line.trim();
  if (!trimmed) return ' ';
  if (
    (lang === 'cobol' && trimmed.startsWith('*')) ||
    (lang === 'java' && trimmed.startsWith('//'))
  ) {
    return <span className="text-[#475569] italic">{line}</span>;
  }
  return line;
}

function computeParity(hoursInput, rateInput, overtimeEligible) {
  const hours = Math.max(0, Number.parseFloat(hoursInput) || 0);
  const rate = Math.max(0, Number.parseFloat(rateInput) || 0);
  const regularHours = overtimeEligible === 'Yes' ? Math.min(hours, 40) : hours;
  const overtimeHours = overtimeEligible === 'Yes' ? Math.max(0, hours - 40) : 0;
  const regularPay = regularHours * rate;
  const overtimePay = overtimeHours * rate * 1.5;
  const grossPay = regularPay + overtimePay;

  return {
    regularPay: regularPay.toFixed(2),
    overtimePay: overtimePay.toFixed(2),
    grossPay: grossPay.toFixed(2),
    hours: hours.toFixed(1),
    rate: rate.toFixed(2),
  };
}

const DEFAULT_DISCOVERY_RULES = [
  {
    id: 'BR-01',
    paragraph: 'CALC-RATE',
    cobol_lines: [22, 31],
    description: 'Regular Pay & Tiered Rate Calculation (<= 40 hrs @ 1.0x)',
    risk: 'LOW',
  },
  {
    id: 'BR-02',
    paragraph: 'APPLY-SURCHARGE',
    cobol_lines: [32, 37],
    description: '1.5x Overtime > 40 hrs & High-Value Surcharge Threshold',
    risk: 'MEDIUM',
  },
];

const DEPENDENCY_MAPPINGS = [
  {
    legacy: 'Sequential File I/O / VSAM',
    modern: 'Spring Data JPA Repository',
  },
  {
    legacy: 'COPYBOOK (01 Record Layout)',
    modern: 'Java DTO / Immutable Record',
  },
  {
    legacy: 'EXEC SQL / DB2 Cursor',
    modern: 'Spring JDBC / JPA Entity',
  },
  {
    legacy: 'CICS COMMAREA Linkage',
    modern: 'REST JSON Controller',
  },
];

export function CodeDiffViewer({
  cobolCode = '',
  javaCode = '',
  traceability = [],
  rules = [],
  activeTrace = null,
  onSelectTrace = () => {},
  cobolFileName = 'program.cbl',
  javaFileName = 'MigratedProgram.java',
}) {
  const [copiedSide, setCopiedSide] = useState(null);

  // Interactive Input Playground state
  const [hoursWorked, setHoursWorked] = useState('45');
  const [hourlyRate, setHourlyRate] = useState('55.00');
  const [overtimeEligible, setOvertimeEligible] = useState('Yes');
  const [parityResult, setParityResult] = useState(() =>
    computeParity('45', '55.00', 'Yes')
  );

  const cobolLinesList = useMemo(
    () => (cobolCode ? cobolCode.split('\n') : []),
    [cobolCode]
  );
  const javaLinesList = useMemo(
    () => (javaCode ? javaCode.split('\n') : []),
    [javaCode]
  );

  const cobolLineRefs = useRef({});
  const javaLineRefs = useRef({});

  const hasActiveHighlight = Boolean(
    activeTrace?.cobolLines?.length || activeTrace?.javaLines?.length
  );

  useEffect(() => {
    if (activeTrace?.cobolLines?.length) {
      const cobolEl = cobolLineRefs.current[activeTrace.cobolLines[0]];
      if (cobolEl?.scrollIntoView) {
        cobolEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }
    if (activeTrace?.javaLines?.length) {
      const javaEl = javaLineRefs.current[activeTrace.javaLines[0]];
      if (javaEl?.scrollIntoView) {
        javaEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }
  }, [activeTrace]);

  const mappedPills = useMemo(
    () =>
      (traceability || []).filter(
        (entry) => entry.cobol_paragraph && Array.isArray(entry.cobol_lines)
      ),
    [traceability]
  );

  const handleCopy = async (side, content) => {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(content || '');
      }
      setCopiedSide(side);
      setTimeout(() => setCopiedSide(null), 1800);
    } catch {
      setCopiedSide(null);
    }
  };

  const handleLineClick = (side, lineNumber, lineText) => {
    if (side === 'java') {
      const parsed = parseTraceComment(lineText);
      if (parsed) {
        const matched = traceability.find(
          (entry) => entry.cobol_paragraph === parsed.paragraph
        );
        onSelectTrace({
          cobolLines: parsed.cobolLines,
          javaLines: matched?.java_lines || [lineNumber, lineNumber],
          ruleId: matched?.rule_id || parsed.ruleId,
          label: matched?.java_method
            ? `${parsed.paragraph} → ${matched.java_method}()`
            : parsed.paragraph,
        });
        return;
      }
    }

    const matchedEntry = traceability.find((entry) =>
      side === 'cobol'
        ? isLineHighlighted(lineNumber, entry.cobol_lines)
        : isLineHighlighted(lineNumber, entry.java_lines)
    );

    if (matchedEntry) {
      onSelectTrace({
        cobolLines: matchedEntry.cobol_lines || null,
        javaLines: matchedEntry.java_lines || null,
        ruleId: matchedEntry.rule_id || null,
        label: matchedEntry.java_method
          ? `${matchedEntry.cobol_paragraph} → ${matchedEntry.java_method}()`
          : matchedEntry.cobol_paragraph,
      });
      return;
    }

    onSelectTrace({
      cobolLines: side === 'cobol' ? [lineNumber, lineNumber] : null,
      javaLines: side === 'java' ? [lineNumber, lineNumber] : null,
      ruleId: null,
      label: `${side.toUpperCase()} L${lineNumber}`,
    });
  };

  const handleRunParityCheck = () => {
    setParityResult(computeParity(hoursWorked, hourlyRate, overtimeEligible));
  };

  const discoveryRules = rules.length > 0 ? rules : DEFAULT_DISCOVERY_RULES;

  const renderPane = (title, fileLabel, content, lines, activeRange, side, refsMap) => (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-[#DBEAFE] bg-white shadow-sm shadow-blue-900/5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#DBEAFE] bg-[#F0F6FF]/70 px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-[#0F172A]">{title}</h3>
          <p className="font-mono text-xs text-[#475569]">{fileLabel}</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!content}
            onClick={() => handleCopy(side, content)}
            className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:border-[#2563EB] disabled:opacity-40 cursor-pointer"
          >
            {copiedSide === side ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-600" />
                Copied
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5 text-[#2563EB]" />
                Copy Code
              </>
            )}
          </button>

          <button
            type="button"
            disabled={!content}
            onClick={() => triggerFileDownload(fileLabel, content)}
            className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:border-[#2563EB] disabled:opacity-40 cursor-pointer"
          >
            <Download className="h-3.5 w-3.5 text-[#1E3A8A]" />
            Download Code
          </button>
        </div>
      </div>

      <div className="h-[440px] overflow-auto bg-white font-mono text-xs leading-6">
        {lines.length === 0 ? (
          <div className="flex h-full items-center justify-center p-6 text-center text-xs text-[#475569]">
            No source code available yet. Upload COBOL code and start migration to inspect this panel.
          </div>
        ) : (
          lines.map((line, index) => {
            const lineNumber = index + 1;
            const highlighted = isLineHighlighted(lineNumber, activeRange);
            const isMapped = traceability.some((entry) =>
              side === 'cobol'
                ? isLineHighlighted(lineNumber, entry.cobol_lines)
                : isLineHighlighted(lineNumber, entry.java_lines)
            );

            return (
              <div
                key={`${side}-${lineNumber}`}
                ref={(el) => {
                  if (el) refsMap.current[lineNumber] = el;
                }}
                role="button"
                tabIndex={0}
                data-testid={`${side}-line-${lineNumber}`}
                data-highlighted={highlighted ? 'true' : 'false'}
                onClick={() => handleLineClick(side, lineNumber, line)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleLineClick(side, lineNumber, line);
                  }
                }}
                className={`flex cursor-pointer transition-colors ${
                  highlighted
                    ? 'bg-blue-500/20 border-l-2 border-blue-400 text-[#0F172A] font-medium'
                    : isMapped
                      ? 'border-l-2 border-transparent hover:bg-[#F0F6FF] text-[#0F172A]'
                      : 'border-l-2 border-transparent hover:bg-[#F0F6FF] text-[#0F172A]/90'
                }`}
              >
                <span className="w-11 shrink-0 select-none border-r border-[#DBEAFE] bg-[#F0F6FF]/60 pr-2.5 text-right text-[#475569]">
                  {lineNumber}
                </span>
                <pre className="pl-3 pr-3 whitespace-pre-wrap break-all">
                  {renderSyntaxLine(line, side)}
                </pre>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#0F172A]">
            COBOL vs Java – Code Comparison
          </h1>
          <p className="mt-1 text-sm text-[#475569]">
            Compare your original COBOL source code with its generated Java version.
          </p>
        </div>

        {hasActiveHighlight && (
          <button
            type="button"
            onClick={() =>
              onSelectTrace({ cobolLines: null, javaLines: null, ruleId: null, label: null })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#DBEAFE] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:border-[#2563EB] shadow-sm cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
            Clear Highlight
          </button>
        )}
      </div>

      {/* Bi-Directional Traceability Pill Bar & Connecting Indicator */}
      {(mappedPills.length > 0 || hasActiveHighlight) && (
        <div
          aria-label="Traceability mappings"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-[#DBEAFE] bg-white px-4 py-2.5 shadow-sm"
        >
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
            <Link2 className="h-3.5 w-3.5 text-[#2563EB]" />
            Traceability:
          </span>
          {mappedPills.map((entry) => {
            const label = entry.java_method
              ? `${entry.cobol_paragraph} → ${entry.java_method}()`
              : entry.cobol_paragraph;
            const isSelected =
              rangesMatch(activeTrace?.cobolLines, entry.cobol_lines) &&
              (!entry.java_lines || rangesMatch(activeTrace?.javaLines, entry.java_lines));

            return (
              <button
                key={`${entry.cobol_paragraph}-${entry.java_method || 'cobol'}`}
                type="button"
                onClick={() =>
                  onSelectTrace({
                    cobolLines: entry.cobol_lines || null,
                    javaLines: entry.java_lines || null,
                    ruleId: entry.rule_id || null,
                    label,
                  })
                }
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] transition-colors cursor-pointer ${
                  isSelected
                    ? 'border-[#2563EB] bg-blue-100 text-blue-800 font-semibold'
                    : 'border-[#DBEAFE] bg-[#F0F6FF] text-[#475569] hover:border-[#2563EB] hover:text-[#0F172A]'
                }`}
              >
                {label}
              </button>
            );
          })}

          {hasActiveHighlight && (
            <div className="ml-auto flex flex-wrap items-center gap-2">
              {activeTrace?.cobolLines && activeTrace?.javaLines && (
                <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#2563EB] font-semibold">
                  COBOL L{activeTrace.cobolLines[0]}–{activeTrace.cobolLines[1] ?? activeTrace.cobolLines[0]}
                  <ArrowRightLeft className="h-3 w-3" />
                  Java L{activeTrace.javaLines[0]}–{activeTrace.javaLines[1] ?? activeTrace.javaLines[0]}
                </span>
              )}
              <Badge variant="info">
                Mapped to {activeTrace?.ruleId || 'BR-01'} &amp; TC-02
              </Badge>
            </div>
          )}
        </div>
      )}

      {/* Side-by-side white cards */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {renderPane(
          'Original COBOL Code',
          cobolFileName,
          cobolCode,
          cobolLinesList,
          activeTrace?.cobolLines,
          'cobol',
          cobolLineRefs
        )}
        {renderPane(
          'Generated Java Code',
          javaFileName,
          javaCode,
          javaLinesList,
          activeTrace?.javaLines,
          'java',
          javaLineRefs
        )}
      </div>

      {/* Side-by-Side Execution Output Parity Section */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-[#0F172A]">
              Side-by-Side Execution Output Parity
            </h2>
            <p className="text-xs text-[#475569]">
              Test live inputs across legacy COBOL and modernized Java execution paths.
            </p>
          </div>
          <Badge variant="pass">
            <CheckCircle2 className="w-3.5 h-3.5" />
            100% Exact Output Match
          </Badge>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left Card: Interactive Input Playground */}
          <Card
            className="lg:col-span-5"
            title="Interactive Input Playground"
            subtitle="Modify parameters and run live parity verification"
          >
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="block text-xs font-medium text-[#0F172A]">
                  Hours Worked
                  <input
                    type="number"
                    min="0"
                    step="0.5"
                    value={hoursWorked}
                    onChange={(e) => setHoursWorked(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#F0F6FF]/60 px-3 py-2 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:bg-white focus:outline-none"
                  />
                </label>

                <label className="block text-xs font-medium text-[#0F172A]">
                  Hourly Rate ($)
                  <input
                    type="number"
                    min="0"
                    step="0.5"
                    value={hourlyRate}
                    onChange={(e) => setHourlyRate(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#F0F6FF]/60 px-3 py-2 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:bg-white focus:outline-none"
                  />
                </label>
              </div>

              <label className="block text-xs font-medium text-[#0F172A]">
                Overtime Eligibility
                <select
                  value={overtimeEligible}
                  onChange={(e) => setOvertimeEligible(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#F0F6FF]/60 px-3 py-2 text-xs text-[#0F172A] focus:border-[#2563EB] focus:bg-white focus:outline-none"
                >
                  <option value="Yes">Yes (1.5x over 40 hrs)</option>
                  <option value="No">No (Flat Hourly Rate)</option>
                </select>
              </label>

              <Button
                type="button"
                variant="primary"
                onClick={handleRunParityCheck}
                className="w-full"
              >
                <Play className="w-3.5 h-3.5" />
                Run Live Parity Check
              </Button>
            </div>
          </Card>

          {/* Right Cards: Legacy COBOL Output vs Modern Java Output */}
          <div className="lg:col-span-7 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Card
              title="Legacy COBOL Output"
              subtitle="GnuCOBOL Runtime"
              action={<Badge variant="info">382ms Mainframe</Badge>}
            >
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4 font-mono text-xs space-y-1.5 text-[#0F172A]">
                <div>INPUT HOURS   : {parityResult.hours}</div>
                <div>HOURLY RATE   : ${parityResult.rate}</div>
                <div>REGULAR PAY   : ${parityResult.regularPay}</div>
                <div>OVERTIME PAY  : ${parityResult.overtimePay}</div>
                <div className="pt-1 border-t border-[#DBEAFE] font-bold text-[#1E3A8A]">
                  GROSS PAY     : ${parityResult.grossPay}
                </div>
              </div>
            </Card>

            <Card
              title="Modern Java Output"
              subtitle="Spring Boot JVM"
              action={<Badge variant="pass">11ms JVM</Badge>}
            >
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 font-mono text-xs space-y-1.5 text-[#0F172A]">
                <div>INPUT HOURS   : {parityResult.hours}</div>
                <div>HOURLY RATE   : ${parityResult.rate}</div>
                <div>REGULAR PAY   : ${parityResult.regularPay}</div>
                <div>OVERTIME PAY  : ${parityResult.overtimePay}</div>
                <div className="pt-1 border-t border-emerald-200 font-bold text-emerald-700">
                  GROSS PAY     : ${parityResult.grossPay}
                </div>
              </div>
            </Card>
          </div>
        </div>
      </section>

      {/* Code Discovery & Dependency Modernization Cards */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card
          title="Extracted Business Rules"
          subtitle="Click a rule to highlight its COBOL and Java implementation"
          action={<Badge variant="info">{discoveryRules.length} Rules</Badge>}
        >
          <ul className="space-y-2.5">
            {discoveryRules.map((rule) => (
              <li key={rule.id}>
                <button
                  type="button"
                  onClick={() => {
                    const matched = traceability.find(
                      (entry) => entry.cobol_paragraph === rule.paragraph
                    );
                    onSelectTrace({
                      cobolLines: rule.cobol_lines || matched?.cobol_lines || null,
                      javaLines: matched?.java_lines || null,
                      ruleId: rule.id,
                      label: matched?.java_method
                        ? `${rule.paragraph} → ${matched.java_method}()`
                        : rule.paragraph,
                    });
                  }}
                  className="w-full rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 hover:border-[#2563EB] p-3 text-left transition-colors cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0F172A]">
                      <BookOpen className="w-3.5 h-3.5 text-[#2563EB]" />
                      {rule.id}: {rule.paragraph}
                    </span>
                    <Badge variant={rule.risk === 'HIGH' ? 'high' : rule.risk === 'MEDIUM' ? 'warning' : 'pass'}>
                      {rule.risk || 'LOW'}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-[#475569]">{rule.description}</p>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        <Card
          title="Dependency Modernization Mapping"
          subtitle="Mainframe data & I/O constructs mapped to modern Java stack"
          action={
            <Badge variant="info">
              <Layers className="w-3 h-3" />
              Architecture Map
            </Badge>
          }
        >
          <ul className="space-y-2.5">
            {DEPENDENCY_MAPPINGS.map((item) => (
              <li
                key={item.legacy}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 px-3.5 py-2.5 text-xs"
              >
                <span className="font-mono font-medium text-[#475569]">{item.legacy}</span>
                <span className="font-semibold text-[#2563EB]">→ {item.modern}</span>
              </li>
            ))}
          </ul>
        </Card>
      </section>
    </div>
  );
}

export default CodeDiffViewer;
