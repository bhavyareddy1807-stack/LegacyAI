import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Copy,
  Check,
  Download,
  Link2,
  X,
  ArrowRightLeft,
  CheckCircle2,
  AlertTriangle,
  Clock,
  BookOpen,
  Wrench,
} from 'lucide-react';
import { Badge } from '../ui/Badge';
import { Card } from '../ui/Card';
import { computeCaseAccuracy, computeOutputAccuracy } from '../../utils/accuracy';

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

function formatFindingSeverityLabel(severity) {
  const key = String(severity || 'INFO').toUpperCase();
  if (key === 'CRITICAL') return { label: 'Critical', variant: 'critical' };
  if (key === 'WARNING') return { label: 'Warning', variant: 'warning' };
  return { label: 'Informational', variant: 'info' };
}

export function CodeDiffViewer({
  cobolCode = '',
  javaCode = '',
  traceability = [],
  rules = [],
  findings = [],
  unsupportedConstructs = [],
  errors = [],
  testResults = [],
  testsExecuted = false,
  activeTrace = null,
  onSelectTrace = () => {},
  cobolFileName = 'program.cbl',
  javaFileName = 'MigratedProgram.java',
}) {
  const [copiedSide, setCopiedSide] = useState(null);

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

  const passedTests = (Array.isArray(testResults) ? testResults : []).filter((t) => t.status === 'PASS').length;
  const failedTests = (Array.isArray(testResults) ? testResults : []).filter((t) => t.status === 'FAIL').length;
  const parityStatus = !testsExecuted || testResults.length === 0
    ? { label: 'Pending Validation', variant: 'pending', Icon: Clock }
    : failedTests === 0
      ? { label: 'Exact Output Match', variant: 'pass', Icon: CheckCircle2 }
      : { label: `${failedTests} Mismatch(es) Detected`, variant: 'fail', Icon: AlertTriangle };
  const ParityIcon = parityStatus.Icon;
  const outputAccuracy = computeOutputAccuracy(testResults, testsExecuted);

  const renderPane = (title, fileLabel, content, lines, activeRange, side, refsMap) => (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-[#DBEAFE] bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#DBEAFE] bg-[#F0F6FF]/70 px-4 py-3">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-[#0F172A]">{title}</h3>
            <span className="rounded-md bg-white border border-[#DBEAFE] px-1.5 py-0.5 font-mono text-[10px] text-[#475569]">
              {lines.length} lines
            </span>
          </div>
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

  const hasCriticalUnsupported = unsupportedConstructs.some(
    (u) => String(u.severity || '').toUpperCase() === 'CRITICAL'
  );
  const supportStatus =
    errors.length > 0
      ? { label: 'Conversion Failed', variant: 'fail' }
      : hasCriticalUnsupported
        ? { label: 'Unsupported', variant: 'fail' }
        : unsupportedConstructs.length > 0
          ? { label: 'Partially Supported', variant: 'warning' }
          : javaCode
            ? { label: 'Supported', variant: 'pass' }
            : { label: 'Pending Conversion', variant: 'pending' };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#0F172A]">
            COBOL vs Java – Code Comparison
          </h1>
          <p className="mt-1 text-sm text-[#475569]">
            Compare your original COBOL source code with its generated Java version.
          </p>
          <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1 font-mono text-[#0F172A]">
              {cobolFileName}
            </span>
            <span className="text-[#475569]">→</span>
            <span className="rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1 font-mono text-[#0F172A]">
              {javaFileName}
            </span>
            <Badge variant={supportStatus.variant}>{supportStatus.label}</Badge>
          </div>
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

      {/* Top Traceability Bar */}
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
              {activeTrace?.ruleId && (
                <Badge variant="info">Rule {activeTrace.ruleId}</Badge>
              )}
            </div>
          )}
        </div>
      )}

      {/* Side-by-side Code Panels */}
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

      {/* A. Side-by-Side Execution Output Parity */}
      <Card
        title="Side-by-Side Execution Output Parity"
        subtitle="Original COBOL execution output compared against generated Java execution output"
        action={
          <div className="flex flex-wrap items-center gap-2">
            {testsExecuted && testResults.length > 0 && (
              <Badge variant={failedTests === 0 ? 'pass' : 'warning'}>
                Output Accuracy: {outputAccuracy.label}
              </Badge>
            )}
            <Badge variant={parityStatus.variant}>
              <ParityIcon className="w-3.5 h-3.5" />
              {parityStatus.label}
            </Badge>
          </div>
        }
      >
        {!testsExecuted || testResults.length === 0 ? (
          <p className="text-xs text-[#475569]">
            Execution output comparison is pending. Run behavioural equivalence testing on the Test Results page to compare actual COBOL and Java outputs.
          </p>
        ) : (
          <div className="space-y-3">
            <div className="text-xs text-[#475569]">
              Passed <span className="font-semibold text-emerald-700">{passedTests}</span> of{' '}
              <span className="font-semibold text-[#0F172A]">{testResults.length}</span> test cases.
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {(Array.isArray(testResults) && testResults.length > 0 ? testResults : []).map((tc) => {
                const isPass = tc.status === 'PASS';
                return (
                  <div
                    key={tc.case_id}
                    className={`rounded-xl border p-3.5 space-y-2 text-xs ${
                      isPass ? 'border-[#DBEAFE] bg-[#F0F6FF]/50' : 'border-rose-200 bg-rose-50/40'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-[#0F172A]">
                        {tc.case_id} — {tc.label || 'Execution Case'}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <Badge variant={isPass ? 'pass' : 'fail'}>
                          Accuracy: {computeCaseAccuracy(tc)}
                        </Badge>
                        <Badge variant={isPass ? 'pass' : 'fail'}>
                          {isPass ? 'Match' : 'Mismatch'}
                        </Badge>
                      </div>
                    </div>
                    <div className="font-mono text-[11px] text-[#475569]">
                      Input: {tc.input || '—'}
                    </div>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                      <div className="rounded-lg border border-[#DBEAFE] bg-white p-2">
                        <span className="block text-[10px] font-sans font-semibold text-[#475569]">
                          COBOL Output
                        </span>
                        <span className="text-[#0F172A]">{tc.cobol_out ?? '—'}</span>
                      </div>
                      <div className="rounded-lg border border-[#DBEAFE] bg-white p-2">
                        <span className="block text-[10px] font-sans font-semibold text-[#475569]">
                          Java Output
                        </span>
                        <span className="text-[#0F172A]">{tc.java_out ?? '—'}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </Card>

      {/* Unsupported Syntax Warnings Visibility */}
      {unsupportedConstructs.length > 0 && (
        <Card
          title="Unsupported COBOL Syntax Warnings"
          subtitle="Constructs flagged during parsing that may require manual review"
          action={
            <Badge variant="warning">
              <AlertTriangle className="w-3.5 h-3.5" />
              {unsupportedConstructs.length} Construct{unsupportedConstructs.length === 1 ? '' : 's'}
            </Badge>
          }
        >
          <ul className="space-y-2.5">
            {(Array.isArray(unsupportedConstructs) ? unsupportedConstructs : []).map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() =>
                    onSelectTrace({
                      cobolLines: [item.line, item.line],
                      javaLines: null,
                      ruleId: item.id,
                      label: `${item.construct} (COBOL L${item.line})`,
                    })
                  }
                  className="w-full rounded-xl border border-amber-200 bg-amber-50/40 hover:border-amber-400 p-3 text-left transition-colors space-y-1 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-[#0F172A]">
                      {item.construct} • COBOL Line {item.line}
                    </span>
                    <Badge variant={item.severity === 'CRITICAL' ? 'critical' : 'warning'}>
                      {item.severity}
                    </Badge>
                  </div>
                  <div className="font-mono text-[11px] text-[#0F172A]">{item.statement}</div>
                  <p className="text-[#475569]">{item.reason}</p>
                  <p className="text-[#2563EB] font-medium">Suggested Action: {item.suggestion}</p>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {/* B. Extracted Business Rules & C. Code Review Findings */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 items-start">
        <Card
          title="Extracted Business Rules"
          subtitle="Click any rule to highlight its COBOL source and Java method"
          action={<Badge variant="info">{rules.length} Rules</Badge>}
        >
          {rules.length === 0 ? (
            <p className="text-xs text-[#475569]">
              No extracted business rules available for this session yet.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {(Array.isArray(rules) ? rules : []).map((rule) => {
                const matched = traceability.find(
                  (entry) => entry.cobol_paragraph === rule.paragraph
                );
                const isActive = activeTrace?.ruleId === rule.id;
                return (
                  <li key={rule.id}>
                    <button
                      type="button"
                      data-testid={`rule-card-${rule.id}`}
                      onClick={() =>
                        onSelectTrace({
                          cobolLines: rule.cobol_lines || matched?.cobol_lines || null,
                          javaLines: matched?.java_lines || null,
                          ruleId: rule.id,
                          label: matched?.java_method
                            ? `${rule.paragraph} → ${matched.java_method}()`
                            : rule.paragraph,
                        })
                      }
                      className={`w-full rounded-xl border p-3 text-left transition-all cursor-pointer ${
                        isActive
                          ? 'border-[#2563EB] ring-1 ring-[#2563EB] bg-blue-50'
                          : 'border-[#DBEAFE] bg-[#F0F6FF]/50 hover:border-[#2563EB]'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0F172A]">
                          <BookOpen className="w-3.5 h-3.5 text-[#2563EB]" />
                          {rule.id}: {rule.paragraph}
                        </span>
                        {matched?.java_method && (
                          <span className="font-mono text-[11px] font-semibold text-[#2563EB]">
                            → {matched.java_method}()
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-[#475569]">{rule.description}</p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card
          title="Code Review Findings"
          subtitle="Logic, construct, precision, and behavioural parity findings"
          action={<Badge variant="info">{findings.length} Findings</Badge>}
        >
          {findings.length === 0 ? (
            <p className="text-xs text-[#475569]">
              No code review findings recorded for this session yet.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {(Array.isArray(findings) ? findings : []).map((finding) => {
                const sev = formatFindingSeverityLabel(finding.severity);
                const isActive = activeTrace?.ruleId === finding.id;
                return (
                  <li key={finding.id}>
                    <button
                      type="button"
                      data-testid={`finding-card-${finding.id}`}
                      onClick={() =>
                        onSelectTrace({
                          cobolLines: finding.cobol_line
                            ? [finding.cobol_line, finding.cobol_line]
                            : null,
                          javaLines: finding.java_line
                            ? [finding.java_line, finding.java_line]
                            : null,
                          ruleId: finding.id,
                          label: `${finding.id}: COBOL L${finding.cobol_line} ↔ Java L${finding.java_line}`,
                        })
                      }
                      className={`w-full rounded-xl border p-3 text-left transition-all cursor-pointer ${
                        isActive
                          ? 'border-[#2563EB] ring-1 ring-[#2563EB] bg-blue-50'
                          : 'border-[#DBEAFE] bg-[#F0F6FF]/50 hover:border-[#2563EB]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[#0F172A]">
                          {finding.category}
                          {finding.rule_id ? ` • Rule ${finding.rule_id}` : ''}
                        </span>
                        <Badge variant={sev.variant}>{sev.label}</Badge>
                      </div>
                      <p className="mt-1 text-xs text-[#475569]">{finding.message}</p>
                      {finding.suggested_fix && (
                        <div className="mt-2 rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1.5 text-[11px] text-[#475569]">
                          <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                            <Wrench className="h-3 w-3" />
                            Suggested Fix:
                          </span>{' '}
                          {finding.suggested_fix}
                        </div>
                      )}
                      {finding.cobol_line && finding.java_line && (
                        <div className="mt-2 font-mono text-[11px] text-[#2563EB]">
                          COBOL L{finding.cobol_line} ↔ Java L{finding.java_line}
                        </div>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}

export default CodeDiffViewer;
