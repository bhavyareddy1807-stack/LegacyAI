import { useEffect, useMemo, useRef, useState } from 'react';
import { Copy, Check, Download, Link2, X } from 'lucide-react';
import { Badge } from '../ui/Badge';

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
    return <span className="text-[#64748B] italic">{line}</span>;
  }
  return line;
}

export function CodeDiffViewer({
  cobolCode = '',
  javaCode = '',
  traceability = [],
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

  const renderPane = (title, fileLabel, content, lines, activeRange, side, refsMap) => (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-[#E2EAF2] bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2EAF2] bg-[#F5F8FC] px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-[#26364B]">{title}</h3>
          <p className="font-mono text-xs text-[#64748B]">{fileLabel}</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!content}
            onClick={() => handleCopy(side, content)}
            className="inline-flex items-center gap-1 rounded-lg border border-[#E2EAF2] bg-white px-2.5 py-1.5 text-xs font-medium text-[#26364B] hover:border-[#4A8AB8] disabled:opacity-40 cursor-pointer"
          >
            {copiedSide === side ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-600" />
                Copied
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5 text-[#4A8AB8]" />
                Copy Code
              </>
            )}
          </button>

          <button
            type="button"
            disabled={!content}
            onClick={() => triggerFileDownload(fileLabel, content)}
            className="inline-flex items-center gap-1 rounded-lg border border-[#E2EAF2] bg-white px-2.5 py-1.5 text-xs font-medium text-[#26364B] hover:border-[#4A8AB8] disabled:opacity-40 cursor-pointer"
          >
            <Download className="h-3.5 w-3.5 text-[#344F91]" />
            Download Code
          </button>
        </div>
      </div>

      <div className="h-[440px] overflow-auto bg-white font-mono text-xs leading-6">
        {lines.length === 0 ? (
          <div className="flex h-full items-center justify-center p-6 text-center text-xs text-[#64748B]">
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
                    ? 'bg-blue-500/20 border-l-2 border-blue-400 text-[#26364B] font-medium'
                    : isMapped
                      ? 'border-l-2 border-transparent hover:bg-[#F5F8FC] text-[#26364B]'
                      : 'border-l-2 border-transparent hover:bg-[#F5F8FC] text-[#26364B]/90'
                }`}
              >
                <span className="w-11 shrink-0 select-none border-r border-[#E2EAF2] bg-[#F5F8FC]/60 pr-2.5 text-right text-[#64748B]">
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
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#26364B]">
            COBOL vs Java – Code Comparison
          </h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Compare your original COBOL source code with its generated Java version.
          </p>
        </div>

        {hasActiveHighlight && (
          <button
            type="button"
            onClick={() =>
              onSelectTrace({ cobolLines: null, javaLines: null, ruleId: null, label: null })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2EAF2] bg-white px-3 py-1.5 text-xs font-semibold text-[#26364B] hover:border-[#4A8AB8] shadow-sm cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
            Clear Highlight
          </button>
        )}
      </div>

      {/* Structural & Traceability Mapping Bar */}
      {mappedPills.length > 0 && (
        <div
          aria-label="Traceability mappings"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E2EAF2] bg-white px-4 py-2.5 shadow-sm"
        >
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#26364B]">
            <Link2 className="h-3.5 w-3.5 text-[#4A8AB8]" />
            Mapped Logic Blocks:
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
                    ? 'border-[#344F91] bg-[#83D6E5]/25 text-[#344F91] font-semibold'
                    : 'border-[#E2EAF2] bg-[#F5F8FC] text-[#64748B] hover:border-[#4A8AB8] hover:text-[#26364B]'
                }`}
              >
                {label}
              </button>
            );
          })}
          {activeTrace?.label && (
            <Badge variant="info" className="ml-auto">
              Active: {activeTrace.label}
            </Badge>
          )}
        </div>
      )}

      {/* Equally sized side-by-side white cards */}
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
    </div>
  );
}

export default CodeDiffViewer;
