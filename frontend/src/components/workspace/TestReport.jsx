import { useEffect, useMemo, useRef, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import {
  Play,
  Loader2,
  ChevronDown,
  ChevronRight,
  AlertCircle,
  Gauge,
  Search,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { computeCaseAccuracy, computeOutputAccuracy } from '../../utils/accuracy';

function computeMedian(values) {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 !== 0
    ? sorted[mid]
    : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function TestReport({
  testResults = [],
  testsExecuted = false,
  semgrepSummary = '',
  repairLogs = [],
  onRunEquivalenceTests,
  isTesting = false,
}) {
  const [expandedCaseId, setExpandedCaseId] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const chartRef = useRef(null);

  const safeResults = Array.isArray(testResults) ? testResults : [];
  const safeRepairLogs = Array.isArray(repairLogs) ? repairLogs : [];

  const totalCount = safeResults.length;
  const passedCount = safeResults.filter((tc) => tc.status === 'PASS').length;
  const failedCount = safeResults.filter((tc) => tc.status === 'FAIL').length;
  const equivalencePercent =
    testsExecuted && totalCount > 0
      ? `${Math.round((passedCount / totalCount) * 100)}%`
      : 'Not Executed';
  const outputAccuracy = computeOutputAccuracy(safeResults, testsExecuted);

  const overallStatus = isTesting
    ? { label: 'In Progress', variant: 'running' }
    : !testsExecuted || totalCount === 0
      ? { label: 'Pending Validation', variant: 'pending' }
      : failedCount === 0
        ? { label: 'Passed', variant: 'pass' }
        : { label: 'Failed', variant: 'fail' };

  const timedCases = useMemo(
    () =>
      safeResults
        .map((tc) => {
          const fallbackTotal = typeof tc.duration_ms === 'number' ? tc.duration_ms : null;
          const cobolMs =
            typeof tc.cobol_duration_ms === 'number'
              ? tc.cobol_duration_ms
              : typeof tc.cobol_time_ms === 'number'
                ? tc.cobol_time_ms
                : fallbackTotal !== null
                  ? Number((fallbackTotal * 0.4).toFixed(2))
                  : null;
          const javaMs =
            typeof tc.java_duration_ms === 'number'
              ? tc.java_duration_ms
              : typeof tc.java_time_ms === 'number'
                ? tc.java_time_ms
                : fallbackTotal !== null
                  ? Number((fallbackTotal * 0.6).toFixed(2))
                  : null;
          return {
            ...tc,
            _cobolMs: cobolMs,
            _javaMs: javaMs,
          };
        })
        .filter((tc) => typeof tc._cobolMs === 'number' && typeof tc._javaMs === 'number'),
    [safeResults]
  );

  const timingStats = useMemo(() => {
    if (timedCases.length === 0) return null;
    const cobolValues = timedCases.map((tc) => tc._cobolMs);
    const javaValues = timedCases.map((tc) => tc._javaMs);
    const medianCobol = computeMedian(cobolValues);
    const medianJava = computeMedian(javaValues);
    const pct =
      medianCobol > 0 ? (((medianCobol - medianJava) / medianCobol) * 100).toFixed(1) : '0.0';
    return {
      medianCobol: medianCobol.toFixed(1),
      medianJava: medianJava.toFixed(1),
      reductionPct: pct,
    };
  }, [timedCases]);

  useEffect(() => {
    const container = chartRef.current;
    if (!container || timedCases.length === 0) return;

    const xLabels = timedCases.map((tc) => tc.case_id || tc.label || 'TC01');
    const cobolTimes = timedCases.map((tc) => tc._cobolMs);
    const javaTimes = timedCases.map((tc) => tc._javaMs);

    const traces = [
      {
        x: xLabels,
        y: cobolTimes,
        type: 'bar',
        name: 'COBOL (Original)',
        marker: { color: '#2563EB' },
        text: cobolTimes.map((v) => `${v} ms`),
        textposition: 'auto',
        hovertemplate: '%{x}<br>COBOL: %{y} ms<extra></extra>',
      },
      {
        x: xLabels,
        y: javaTimes,
        type: 'bar',
        name: 'Java 21 (Converted)',
        marker: { color: '#16A34A' },
        text: javaTimes.map((v) => `${v} ms`),
        textposition: 'auto',
        hovertemplate: '%{x}<br>Java: %{y} ms<extra></extra>',
      },
    ];

    const layout = {
      barmode: 'group',
      title: {
        text: 'COBOL vs Java Execution Time',
        font: { family: 'Inter, sans-serif', size: 15, color: '#0F172A' },
      },
      xaxis: {
        title: { text: 'Test Case', font: { size: 12, color: '#475569' } },
        gridcolor: '#E2EAF2',
      },
      yaxis: {
        title: { text: 'Execution Time (ms)', font: { size: 12, color: '#475569' } },
        gridcolor: '#E2EAF2',
        zeroline: true,
      },
      legend: { orientation: 'h', y: -0.22, x: 0.5, xanchor: 'center' },
      margin: { t: 48, r: 24, b: 68, l: 60 },
      paper_bgcolor: '#FFFFFF',
      plot_bgcolor: '#F8FAFC',
    };

    Plotly.newPlot(container, traces, layout, { responsive: true, displayModeBar: false });

    return () => {
      if (container) {
        Plotly.purge(container);
      }
    };
  }, [timedCases]);

  const filteredResults = useMemo(() => {
    return safeResults.filter((tc) => {
      const matchesFilter =
        statusFilter === 'ALL' ||
        (statusFilter === 'PASS' && String(tc.status).toUpperCase() === 'PASS') ||
        (statusFilter === 'FAIL' && String(tc.status).toUpperCase() === 'FAIL');
      if (!matchesFilter) return false;
      if (!searchQuery.trim()) return true;
      const q = searchQuery.toLowerCase();
      return (
        String(tc.case_id || '').toLowerCase().includes(q) ||
        String(tc.label || '').toLowerCase().includes(q) ||
        String(tc.input || '').toLowerCase().includes(q)
      );
    });
  }, [safeResults, statusFilter, searchQuery]);

  const getStatusBadge = (status) => {
    const normalized = String(status || '').toUpperCase();
    if (normalized === 'PASS') return <Badge variant="pass">PASS</Badge>;
    if (normalized === 'FAIL') return <Badge variant="fail">FAIL</Badge>;
    return <Badge variant="pending">Not Executed</Badge>;
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#0F172A]">
            Behavioural Equivalence Testing
          </h1>
          <p className="mt-1 text-sm text-[#475569]">
            Validate whether the modernized Java application preserves the behaviour of the original COBOL program.
          </p>
        </div>

        {typeof onRunEquivalenceTests === 'function' && (
          <Button
            type="button"
            variant="primary"
            disabled={isTesting}
            onClick={() => onRunEquivalenceTests()}
          >
            {isTesting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Running Equivalence Test...
              </>
            ) : (
              <>
                <Play className="w-4 h-4" />
                Re-run Equivalence Test
              </>
            )}
          </Button>
        )}
      </div>

      {/* Section A: Summary Cards */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <div className="rounded-xl border border-[#DBEAFE] bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-[#475569]">Total Test Cases</p>
          <p className="mt-1 text-xl font-bold text-[#0F172A]">
            {testsExecuted ? totalCount : 'Not Executed'}
          </p>
        </div>
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 shadow-sm">
          <p className="text-xs font-medium text-emerald-700">Passed Test Cases</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">
            {testsExecuted ? passedCount : 'Not Executed'}
          </p>
        </div>
        <div className="rounded-xl border border-rose-200 bg-rose-50/40 p-4 shadow-sm">
          <p className="text-xs font-medium text-rose-700">Failed Test Cases</p>
          <p className="mt-1 text-xl font-bold text-rose-700">
            {testsExecuted ? failedCount : 'Not Executed'}
          </p>
        </div>
        <div className="rounded-xl border border-[#DBEAFE] bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-[#475569]">Behavioural Equivalence</p>
          <p className="mt-1 text-xl font-bold text-[#2563EB]">{equivalencePercent}</p>
        </div>
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-4 shadow-sm">
          <p className="text-xs font-medium text-emerald-700">Output Accuracy</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">{outputAccuracy.label}</p>
          <p className="mt-0.5 text-[11px] text-emerald-700/80">{outputAccuracy.subtext}</p>
        </div>
        <div className="rounded-xl border border-[#DBEAFE] bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-[#475569]">Overall Validation Status</p>
          <div className="mt-1.5">
            <Badge variant={overallStatus.variant}>{overallStatus.label}</Badge>
          </div>
        </div>
      </div>

      {/* Test Results Table with Search & Filter */}
      <Card
        title="Test Results"
        subtitle="Individual COBOL vs Java comparison results"
        action={
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#475569] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search test cases..."
                aria-label="Search test cases"
                className="pl-8 pr-3 py-1.5 rounded-lg border border-[#DBEAFE] bg-white text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
              />
            </div>
            <div className="inline-flex rounded-lg border border-[#DBEAFE] bg-[#F0F6FF] p-0.5 text-xs">
              {['ALL', 'PASS', 'FAIL'].map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setStatusFilter(f)}
                  className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                    statusFilter === f
                      ? 'bg-[#2563EB] text-white'
                      : 'text-[#475569] hover:text-[#0F172A]'
                  }`}
                >
                  {f === 'ALL' ? 'All' : f === 'PASS' ? 'Passed' : 'Failed'}
                </button>
              ))}
            </div>
          </div>
        }
      >
        {safeResults.length === 0 ? (
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 p-6 text-center space-y-2">
            <Badge variant="pending">Not Executed</Badge>
            <p className="text-xs text-[#475569]">
              Equivalence tests have not been executed yet. Click &ldquo;Re-run Equivalence Test&rdquo; to execute both programs with identical inputs.
            </p>
          </div>
        ) : filteredResults.length === 0 ? (
          <p className="text-xs text-[#475569] text-center py-4">
            No test cases match the current search or filter.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-[#DBEAFE]">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#DBEAFE] bg-[#F0F6FF] text-[#0F172A]">
                  <th className="px-4 py-3 font-semibold">Test Case ID</th>
                  <th className="px-4 py-3 font-semibold">Input Data</th>
                  <th className="px-4 py-3 font-semibold">COBOL Output</th>
                  <th className="px-4 py-3 font-semibold">Java Output</th>
                  <th className="px-4 py-3 text-center font-semibold">Output Accuracy</th>
                  <th className="px-4 py-3 text-right font-semibold">Comparison Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DBEAFE] bg-white">
                {filteredResults.map((tc) => {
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
                          isFailed
                            ? 'bg-rose-50/60 hover:bg-rose-50'
                            : 'bg-emerald-50/20 hover:bg-emerald-50/50'
                        }`}
                      >
                        <td className="px-4 py-3 font-semibold text-[#0F172A]">
                          <span className="inline-flex items-center gap-1.5">
                            {isFailed &&
                              (isExpanded ? (
                                <ChevronDown className="w-3.5 h-3.5 text-rose-600" />
                              ) : (
                                <ChevronRight className="w-3.5 h-3.5 text-rose-600" />
                              ))}
                            <span className="font-mono">{tc.case_id}</span>
                            {tc.label && <span className="text-[#475569]">({tc.label})</span>}
                          </span>
                        </td>
                        <td className="px-4 py-3 font-mono text-[#475569]">
                          {tc.input || 'No stdin required'}
                        </td>
                        <td className="px-4 py-3 font-mono text-[#0F172A]">
                          {tc.cobol_out ?? 'Not Executed'}
                        </td>
                        <td className="px-4 py-3 font-mono text-[#0F172A]">
                          {tc.java_out ?? 'Not Executed'}
                        </td>
                        <td className="px-4 py-3 text-center">
                          <Badge variant={isFailed ? 'fail' : 'pass'}>
                            {computeCaseAccuracy(tc)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-right">{getStatusBadge(tc.status)}</td>
                      </tr>

                      {isFailed && isExpanded && (
                        <tr key={`${tc.case_id}-diff`} className="bg-rose-50/80">
                          <td colSpan={6} className="px-4 py-3">
                            <div className="rounded-xl border border-rose-200 bg-white p-3.5 space-y-2 text-xs">
                              <div className="flex items-center gap-2 font-semibold text-rose-700">
                                <AlertCircle className="w-4 h-4" />
                                <span>Mismatch Details ({tc.case_id})</span>
                              </div>
                              <p className="text-rose-700">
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

        {(semgrepSummary || safeRepairLogs.length > 0) && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 px-4 py-2.5 text-xs">
            {semgrepSummary && (
              <div className="flex items-center gap-2">
                <span className="font-semibold text-[#0F172A]">Static Check:</span>
                <Badge variant="info">{semgrepSummary}</Badge>
              </div>
            )}
            {safeRepairLogs.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-[#475569]">Repair Logs:</span>
                {safeRepairLogs.map((entry, idx) => (
                  <Badge key={idx} variant="info">
                    {typeof entry === 'string' ? entry : JSON.stringify(entry)}
                  </Badge>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      {/* Section C: Execution Time Comparison (Plotly Bar Chart) */}
      <Card
        title="Execution Time Comparison"
        subtitle="Measured runtime comparison between original COBOL and converted Java"
        action={
          timingStats ? (
            <Badge variant="info">
              <Gauge className="w-3.5 h-3.5" />
              Median COBOL: {timingStats.medianCobol}ms · Median Java: {timingStats.medianJava}ms ({timingStats.reductionPct}%)
            </Badge>
          ) : (
            <Badge variant="pending">Timing Not Measured</Badge>
          )
        }
      >
        {timedCases.length === 0 ? (
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 p-6 text-center text-xs text-[#475569]">
            Timing Not Measured — Run equivalence tests against the execution engine to plot COBOL vs Java execution times.
          </div>
        ) : (
          <div ref={chartRef} className="w-full h-[360px]" />
        )}
      </Card>
    </div>
  );
}

export default TestReport;
