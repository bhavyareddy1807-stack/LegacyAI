import { ShieldAlert, BookOpen } from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';

function rangesOverlap(a, b) {
  if (!Array.isArray(a) || !Array.isArray(b) || a.length === 0 || b.length === 0) {
    return false;
  }
  const [aStart, aEnd] = [Number(a[0]), Number(a[1] ?? a[0])];
  const [bStart, bEnd] = [Number(b[0]), Number(b[1] ?? b[0])];
  return aStart <= bEnd && bStart <= aEnd;
}

function getRuleRiskVariant(risk) {
  const key = String(risk || 'LOW').toUpperCase();
  if (key === 'HIGH') return 'high';
  if (key === 'MEDIUM') return 'warning';
  return 'pass';
}

function getRadarSeverityVariant(severity) {
  const key = String(severity || 'LOW').toUpperCase();
  if (key === 'HIGH') return 'high';
  if (key === 'MEDIUM') return 'warning';
  return 'low';
}

export function BusinessRules({
  rules = [],
  risks = [],
  traceability = [],
  activeTrace = null,
  onSelectTrace = () => {},
}) {
  const handleSelectRule = (rule) => {
    const matched = traceability.find(
      (entry) =>
        entry.cobol_paragraph === rule.paragraph ||
        rangesOverlap(entry.cobol_lines, rule.cobol_lines)
    );
    onSelectTrace({
      cobolLines: rule.cobol_lines || matched?.cobol_lines || null,
      javaLines: matched?.java_lines || null,
      ruleId: rule.id,
      label: matched?.java_method
        ? `${rule.paragraph} → ${matched.java_method}()`
        : rule.paragraph,
    });
  };

  const handleSelectRisk = (risk) => {
    const lineNum = Number(risk.line);
    if (!lineNum) return;
    onSelectTrace({
      cobolLines: [lineNum, lineNum],
      javaLines: null,
      ruleId: risk.id,
      label: `${risk.category || risk.title} (COBOL L${lineNum})`,
    });
  };

  return (
    <Card
      title="Business Logic & Risk Analysis"
      subtitle="Click any rule or risk item to highlight mapped lines in the comparison view"
      action={<Badge variant="info">{rules.length} Rules</Badge>}
    >
      <div className="space-y-5">
        <div>
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#64748B]">
            <BookOpen className="h-3.5 w-3.5 text-[#4A8AB8]" />
            Business Rules
          </div>

          {rules.length === 0 ? (
            <p className="rounded-xl border border-[#E2EAF2] bg-[#F5F8FC] p-3 text-xs text-[#64748B]">
              No business rules extracted yet.
            </p>
          ) : (
            <ul className="space-y-2">
              {(Array.isArray(rules) ? rules : []).map((rule) => {
                const isActive = activeTrace?.ruleId === rule.id;
                const lineRange = Array.isArray(rule.cobol_lines)
                  ? `Lines ${rule.cobol_lines[0]}–${rule.cobol_lines[1] ?? rule.cobol_lines[0]}`
                  : 'Lines -';

                return (
                  <li key={rule.id}>
                    <button
                      type="button"
                      data-testid={`rule-card-${rule.id}`}
                      onClick={() => handleSelectRule(rule)}
                      className={`w-full rounded-xl border p-3 text-left transition-all cursor-pointer ${
                        isActive
                          ? 'border-[#344F91] ring-1 ring-[#4A8AB8] bg-[#83D6E5]/15'
                          : 'border-[#E2EAF2] bg-[#F5F8FC]/60 hover:border-[#4A8AB8]'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-bold text-[#26364B]">
                            {rule.id}
                          </span>
                          <Badge variant="info">{rule.paragraph}</Badge>
                          <span className="font-mono text-[11px] text-[#64748B]">
                            {lineRange}
                          </span>
                        </div>
                        <Badge variant={getRuleRiskVariant(rule.risk)}>{rule.risk}</Badge>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-[#26364B]">
                        {rule.description}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div>
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#64748B]">
            <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
            Migration Risks
          </div>

          {risks.length === 0 ? (
            <p className="rounded-xl border border-[#E2EAF2] bg-[#F5F8FC] p-3 text-xs text-[#64748B]">
              No migration risks flagged.
            </p>
          ) : (
            <ul className="space-y-2">
              {risks.map((risk) => {
                const isActive = activeTrace?.ruleId === risk.id;
                return (
                  <li key={risk.id}>
                    <button
                      type="button"
                      data-testid={`risk-card-${risk.id}`}
                      onClick={() => handleSelectRisk(risk)}
                      className={`w-full rounded-xl border p-3 text-left transition-all cursor-pointer ${
                        isActive
                          ? 'border-[#344F91] ring-1 ring-[#4A8AB8] bg-[#83D6E5]/15'
                          : 'border-[#E2EAF2] bg-[#F5F8FC]/60 hover:border-amber-300'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <Badge variant="info">{risk.category || risk.title}</Badge>
                          <span className="font-mono text-[11px] text-[#64748B]">
                            COBOL L{risk.line}
                          </span>
                        </div>
                        <Badge variant={getRadarSeverityVariant(risk.severity)}>
                          {risk.severity}
                        </Badge>
                      </div>
                      <p className="mt-1.5 text-xs text-[#26364B]">
                        {risk.reason || risk.description}
                      </p>
                      {risk.migration_hint && (
                        <p className="mt-1.5 rounded-lg border border-[#E2EAF2] bg-white px-2.5 py-1.5 text-[11px] text-[#64748B]">
                          <span className="font-semibold text-[#344F91]">Hint: </span>
                          {risk.migration_hint}
                        </p>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}

export default BusinessRules;
