import { useState } from 'react';
import { Play, Loader2, ChevronDown, ChevronRight, AlertCircle, Wrench } from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';

export function TestReport({
  testResults = [],
  testsExecuted = false,
  cobolExecStatus = 'Not Executed',
  javaExecStatus = 'Not Executed',
  comparisonStatus = 'Pending Validation',
  semgrepSummary = '',
  repairLogs = [],
  errors = [],
  onRunEquivalenceTests,
  onRepairAndRetest,
  isTesting = false,
}) {
  const [expandedCaseId, setExpandedCaseId] = useState(null);

  const totalCount = testResults.length;
  const passedCount = testResults.filter((tc) => tc.status === 'PASS').length;
  const failedCount = testResults.filter((tc) => tc.status === 'FAIL').length;

  const getStatusBadge = (status) => {
    const normalized = String(status || '').toUpperCase();
    if (normalized === 'PASS') return <Badge variant="pass">PASS</Badge>;
    if (normalized === 'FAIL') return <Badge variant="fail">FAIL</Badge>;
    return <Badge variant="pending">Not Executed</Badge>;
  };

  const summaryItems = [
    { label: 'Total Test Cases', value: testsExecuted ? totalCount : 'Not Executed' },
    { label: 'Passed Test Cases', value: testsExecuted ? passedCount : 'Not Executed' },
    { label: 'Failed Test Cases', value: testsExecuted ? failedCount : 'Not Executed' },
    { label: 'COBOL Execution Status', value: cobolExecStatus },
    { label: 'Java Execution Status', value: javaExecStatus },
    { label: 'Output Comparison Status', value: comparisonStatus },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-[#26364B]">
            Behavioral Equivalence Testing
          </h2>
          <p className="mt-1 text-sm text-[#64748B]">
            Run both programs using identical inputs and compare their outputs to verify that the original functionality is preserved.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {typeof onRepairAndRetest === 'function' && (failedCount > 0 || errors.length > 0) && (
            <Button
              type="button"
              variant="secondary"
              disabled={isTesting}
              onClick={onRepairAndRetest}
            >
              <Wrench className="w-4 h-4" />
              Self-Heal / Repair Java Code
            </Button>
          )}
          {typeof onRunEquivalenceTests === 'function' && (
            <Button
              type="button"
              variant="deep"
              disabled={isTesting}
              onClick={onRunEquivalenceTests}
            >
              {isTesting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Running Equivalence Tests...
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  Run Equivalence Tests
                </>
              )}
            </Button>
          )}
        </div>
      </div>

      {/* Summary Metrics Bar */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {summaryItems.map((item) => (
          <div
            key={item.label}
            className="rounded-xl border border-[#E2EAF2] bg-white p-3.5 shadow-sm"
          >
            <p className="text-[11px] font-medium text-[#64748B]">{item.label}</p>
            <p className="mt-1 text-sm font-bold text-[#26364B]">{item.value}</p>
          </div>
        ))}
      </div>

      {Array.isArray(errors) && errors.length > 0 && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700"
        >
          <div className="flex items-center gap-2 font-semibold mb-1">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>Equivalence Test Error(s)</span>
          </div>
          <ul className="list-disc pl-5 space-y-0.5">
            {errors.map((err, idx) => (
              <li key={idx}>{err}</li>
            ))}
          </ul>
        </div>
      )}

      <Card>
        {testResults.length === 0 ? (
          <div className="rounded-xl border border-[#E2EAF2] bg-[#F5F8FC] p-6 text-center space-y-2">
            <Badge variant="pending">Not Executed</Badge>
            <p className="text-xs text-[#64748B]">
              Equivalence tests have not been executed yet. Click &ldquo;Run Equivalence Tests&rdquo; to execute the COBOL and Java programs with identical inputs.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-[#E2EAF2]">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E2EAF2] bg-[#F5F8FC] text-[#26364B]">
                  <th className="px-4 py-3 font-semibold">Test Case ID</th>
                  <th className="px-4 py-3 font-semibold">Test Case Description</th>
                  <th className="px-4 py-3 font-semibold">Input Data</th>
                  <th className="px-4 py-3 font-semibold">COBOL Output</th>
                  <th className="px-4 py-3 font-semibold">Java Output</th>
                  <th className="px-4 py-3 text-right font-semibold">Comparison Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2EAF2] bg-white">
                {testResults.map((tc) => {
                  const isFailed = String(tc.status || '').toUpperCase() === 'FAIL';
                  const isExpanded = isFailed || expandedCaseId === tc.case_id;

                  return (
                    <>
                      <tr
                        key={tc.case_id}
                        onClick={() =>
                          setExpandedCaseId(expandedCaseId === tc.case_id ? null : tc.case_id)
                        }
                        className={`transition-colors cursor-pointer ${
                          isFailed ? 'bg-rose-50/40 hover:bg-rose-50/70' : 'hover:bg-[#F5F8FC]'
                        }`}
                      >
                        <td className="px-4 py-3 font-mono font-semibold text-[#26364B]">
                          <span className="inline-flex items-center gap-1.5">
                            {isFailed &&
                              (isExpanded ? (
                                <ChevronDown className="w-3.5 h-3.5 text-rose-600" />
                              ) : (
                                <ChevronRight className="w-3.5 h-3.5 text-rose-600" />
                              ))}
                            {tc.case_id}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-[#26364B] font-medium">
                          {tc.label || tc.description || 'Backend Equivalence Case'}
                        </td>
                        <td className="px-4 py-3 font-mono text-[#64748B]">{tc.input || '—'}</td>
                        <td className="px-4 py-3 font-mono text-[#26364B]">{tc.cobol_out ?? 'Not Executed'}</td>
                        <td className="px-4 py-3 font-mono text-[#26364B]">{tc.java_out ?? 'Not Executed'}</td>
                        <td className="px-4 py-3 text-right">{getStatusBadge(tc.status)}</td>
                      </tr>

                      {isFailed && isExpanded && (
                        <tr key={`${tc.case_id}-diff`} className="bg-rose-50/70">
                          <td colSpan={6} className="px-4 py-3">
                            <div className="rounded-xl border border-rose-200 bg-white p-3.5 space-y-2 text-xs">
                              <div className="flex items-center gap-2 font-semibold text-rose-700">
                                <AlertCircle className="w-4 h-4" />
                                <span>Output Mismatch Details ({tc.case_id})</span>
                              </div>
                              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 font-mono text-[11px]">
                                <div className="rounded-lg bg-[#F5F8FC] p-2 border border-[#E2EAF2]">
                                  <span className="block text-[#64748B] font-sans font-semibold mb-0.5">
                                    Input
                                  </span>
                                  {tc.input || '—'}
                                </div>
                                <div className="rounded-lg bg-emerald-50/50 p-2 border border-emerald-200">
                                  <span className="block text-emerald-700 font-sans font-semibold mb-0.5">
                                    Original COBOL Output
                                  </span>
                                  {tc.cobol_out ?? '—'}
                                </div>
                                <div className="rounded-lg bg-rose-50 p-2 border border-rose-200">
                                  <span className="block text-rose-700 font-sans font-semibold mb-0.5">
                                    Generated Java Output
                                  </span>
                                  {tc.java_out ?? '—'}
                                </div>
                              </div>
                              <p className="text-rose-700">
                                <span className="font-semibold">Diff / Explanation: </span>
                                {tc.explanation ||
                                  tc.diff ||
                                  `Expected "${tc.cobol_out}" from COBOL, received "${tc.java_out}" from Java.`}
                              </p>
                            </div>
                          </td>
                        </tr>
                      )}
                    </>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {(semgrepSummary || repairLogs.length > 0) && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2EAF2] bg-[#F5F8FC] px-4 py-2.5 text-xs">
            {semgrepSummary && (
              <div className="flex items-center gap-2">
                <span className="font-semibold text-[#26364B]">Static Check:</span>
                <Badge variant="info">{semgrepSummary}</Badge>
              </div>
            )}
            {repairLogs.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-[#64748B]">Repair Logs:</span>
                {repairLogs.map((entry, idx) => (
                  <Badge key={idx} variant="info">
                    {entry}
                  </Badge>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}

export default TestReport;
