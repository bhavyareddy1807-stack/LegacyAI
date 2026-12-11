import { ArrowLeftRight, CheckCircle2, Wrench } from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';

function getSeverityVariant(severity) {
  const key = String(severity || 'INFO').toUpperCase();
  if (key === 'CRITICAL') return 'critical';
  if (key === 'WARNING') return 'warning';
  return 'info';
}

export function ReviewFindings({
  findings = [],
  activeTrace = null,
  onSelectTrace = () => {},
}) {
  const criticalCount = findings.filter(
    (f) => String(f.severity || '').toUpperCase() === 'CRITICAL'
  ).length;

  const handleSelectFinding = (finding) => {
    onSelectTrace({
      cobolLines: finding.cobol_line ? [finding.cobol_line, finding.cobol_line] : null,
      javaLines: finding.java_line ? [finding.java_line, finding.java_line] : null,
      ruleId: finding.id,
      label: `${finding.id}: COBOL L${finding.cobol_line} ↔ Java L${finding.java_line}`,
    });
  };

  return (
    <Card
      title="Code Review Findings"
      subtitle="Semantic parity, rounding, and Java safety checks"
      action={
        findings.length === 0 ? (
          <Badge variant="pending">Not Executed</Badge>
        ) : criticalCount === 0 ? (
          <Badge variant="pass">
            <CheckCircle2 className="h-3 w-3" />0 critical logic mismatches detected
          </Badge>
        ) : (
          <Badge variant="critical">{criticalCount} Critical</Badge>
        )
      }
    >
      {findings.length === 0 ? (
        <p className="rounded-xl border border-[#E2EAF2] bg-[#F5F8FC] p-3 text-xs text-[#64748B]">
          No code review findings recorded yet.
        </p>
      ) : (
        <ul className="space-y-2.5">
          {findings.map((finding) => {
            const isActive = activeTrace?.ruleId === finding.id;
            return (
              <li key={finding.id}>
                <button
                  type="button"
                  data-testid={`finding-card-${finding.id}`}
                  onClick={() => handleSelectFinding(finding)}
                  className={`w-full rounded-xl border p-3 text-left transition-all cursor-pointer ${
                    isActive
                      ? 'border-[#344F91] ring-1 ring-[#4A8AB8] bg-[#83D6E5]/15'
                      : 'border-[#E2EAF2] bg-[#F5F8FC]/60 hover:border-[#4A8AB8]'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#26364B]">
                      {finding.category}
                      {finding.rule_id ? ` • Rule ${finding.rule_id}` : ''}
                    </span>
                    <Badge variant={getSeverityVariant(finding.severity)}>
                      {finding.severity}
                    </Badge>
                  </div>

                  <p className="mt-1.5 text-xs leading-relaxed text-[#26364B]">
                    {finding.message}
                  </p>

                  {finding.suggested_fix && (
                    <div className="mt-2 rounded-lg border border-[#E2EAF2] bg-white px-2.5 py-1.5 text-[11px] text-[#64748B]">
                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                        <Wrench className="h-3 w-3" />
                        Suggested Fix:
                      </span>{' '}
                      {finding.suggested_fix}
                    </div>
                  )}

                  <div className="mt-2 flex items-center gap-1.5 font-mono text-[11px] text-[#4A8AB8]">
                    <ArrowLeftRight className="h-3 w-3" />
                    <span>
                      COBOL L{finding.cobol_line} ↔ Java L{finding.java_line}
                    </span>
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export default ReviewFindings;
