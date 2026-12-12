import { useEffect, useMemo, useRef, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import {
  Play,
  Loader2,
  ChevronDown,
  ChevronRight,
  AlertCircle,
  Gauge,
  Plus,
  Trash2,
  Wand2,
  Search,
  Upload,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { generateDefaultTestCases } from '../../utils/cobolAnalysis';

function computeMedian(values) {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 !== 0
    ? sorted[mid]
    : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function TestReport({
  cobolCode = '',
  testResults = [],
  testsExecuted = false,
  semgrepSummary = '',
  repairLogs = [],
  onRunEquivalenceTests,
  isTesting = false,
}) {
  const [expandedCaseId, setExpandedCaseId] = useState(null);
  const [customCases, setCustomCases] = useState(() => generateDefaultTestCases(cobolCode));
  const [newCategory, setNewCategory] = useState('Normal');
  const [newLabel, setNewLabel] = useState('');
  const [newInput, setNewInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [fileUploadError, setFileUploadError] = useState('');
  const fileInputRef = useRef(null);
  const chartRef = useRef(null);

  const totalCount = testResults.length;
  const passedCount = testResults.filter((tc) => tc.status === 'PASS').length;
  const failedCount = testResults.filter((tc) => tc.status === 'FAIL').length;
  const equivalencePercent =
    testsExecuted && totalCount > 0
      ? `${Math.round((passedCount / totalCount) * 100)}%`
      : 'Not Executed';

  const overallStatus = isTesting
    ? { label: 'In Progress', variant: 'running' }
    : !testsExecuted || totalCount === 0
      ? { label: 'Pending Validation', variant: 'pending' }
      : failedCount === 0
        ? { label: 'Passed', variant: 'pass' }
        : { label: 'Failed', variant: 'fail' };

  const timedCases = useMemo(
    () =>
      testResults.filter(
        (tc) =>
          typeof tc.cobol_time_ms === 'number' &&
          typeof tc.java_time_ms === 'number'
      ),
    [testResults]
  );

  const timingStats = useMemo(() => {
    if (timedCases.length === 0) return null;
    const cobolValues = timedCases.map((tc) => tc.cobol_time_ms);
    const javaValues = timedCases.map((tc) => tc.java_time_ms);
    const medianCobol = computeMedian(cobolValues);
    const medianJava = computeMedian(javaValues);
    if (medianCobol <= 0) return null;
    const pct = ((medianCobol - medianJava) / medianCobol) * 100;
    return {
      medianCobol: medianCobol.toFixed(1),
      medianJava: medianJava.toFixed(1),
      reductionPct: pct.toFixed(1),
    };
  }, [timedCases]);

  useEffect(() => {
    const container = chartRef.current;
    if (!container || timedCases.length === 0) return;

    const xLabels = timedCases.map((tc) => tc.case_id || tc.label);
    const cobolTimes = timedCases.map((tc) => tc.cobol_time_ms);
    const javaTimes = timedCases.map((tc) => tc.java_time_ms);

    const traces = [
      {
        x: xLabels,
        y: cobolTimes,
        type: 'scatter',
        mode: 'lines+markers+text',
        name: 'COBOL (Original)',
        line: { color: '#2563EB', width: 3 },
        marker: { color: '#2563EB', size: 8 },
        text: cobolTimes.map((v) => `${v} ms`),
        textposition: 'top center',
        hovertemplate: '%{x}<br>COBOL: %{y} ms<extra></extra>',
      },
      {
        x: xLabels,
        y: javaTimes,
        type: 'scatter',
        mode: 'lines+markers+text',
        name: 'Java (Converted)',
        line: { color: '#16A34A', width: 3 },
        marker: { color: '#16A34A', size: 8 },
        text: javaTimes.map((v) => `${v} ms`),
        textposition: 'bottom center',
        hovertemplate: '%{x}<br>Java: %{y} ms<extra></extra>',
      },
    ];

    const layout = {
      title: {
        text: 'COBOL vs Java Execution Time',
        font: { family: 'Inter, sans-serif', size: 15, color: '#0F172A' },
      },
      xaxis: {
        title: { text: 'Program or Test Case', font: { size: 12, color: '#475569' } },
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

  const handleAddCustomCase = (e) => {
    e.preventDefault();
    if (!newInput.trim()) return;
    const nextIndex = customCases.length + 1;
    const nextCase = {
      case_id: `TC-${String(nextIndex).padStart(2, '0')}`,
      category: newCategory,
      label: newLabel.trim() || `${newCategory} Case`,
      input: newInput.trim(),
    };
    setCustomCases((prev) => [...prev, nextCase]);
    setNewLabel('');
    setNewInput('');
  };

  const handleRemoveCase = (caseId) => {
    setCustomCases((prev) => prev.filter((c) => c.case_id !== caseId));
  };

  const handleAutoGenerate = () => {
    setCustomCases(generateDefaultTestCases(cobolCode));
  };

  const handleUploadTestFile = async (e) => {
    setFileUploadError('');
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    try {
      const text = await file.text();
      if (file.name.toLowerCase().endsWith('.json')) {
        const parsed = JSON.parse(text);
        const list = Array.isArray(parsed) ? parsed : parsed.test_cases || [];
        const normalized = list
          .filter((item) => item && (item.input !== undefined || item.input_data !== undefined))
          .map((item, idx) => ({
            case_id: item.case_id || `TC-${String(idx + 1).padStart(2, '0')}`,
            category: item.category || 'File',
            label: item.label || item.description || `Imported Case ${idx + 1}`,
            input: String(item.input ?? item.input_data ?? ''),
          }));
        if (normalized.length === 0) {
          setFileUploadError('JSON file did not contain valid test case objects with "input".');
          return;
        }
        setCustomCases(normalized);
        return;
      }

      // CSV fallback: each non-empty line -> label,input (or input)
      const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      const parsedCsv = lines
        .filter((line, idx) => !(idx === 0 && /input/i.test(line)))
        .map((line, idx) => {
          const parts = line.split(',');
          if (parts.length >= 2) {
            return {
              case_id: `TC-${String(idx + 1).padStart(2, '0')}`,
              category: 'CSV',
              label: parts[0].trim() || `Case ${idx + 1}`,
              input: parts.slice(1).join(',').trim(),
            };
          }
          return {
            case_id: `TC-${String(idx + 1).padStart(2, '0')}`,
            category: 'CSV',
            label: `Case ${idx + 1}`,
            input: line,
          };
        });
      if (parsedCsv.length === 0) {
        setFileUploadError('Test case file was empty.');
        return;
      }
      setCustomCases(parsedCsv);
    } catch {
      setFileUploadError('Could not parse test-case file. Upload valid JSON or CSV.');
    }
  };

  const filteredResults = useMemo(() => {
    return testResults.filter((tc) => {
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
  }, [testResults, statusFilter, searchQuery]);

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
            disabled={isTesting || customCases.length === 0}
            onClick={() => onRunEquivalenceTests(customCases)}
          >
            {isTesting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Running Multiple Input Tests...
              </>
            ) : (
              <>
                <Play className="w-4 h-4" />
                Run Multiple Input Tests ({customCases.length})
              </>
            )}
          </Button>
        )}
      </div>

      {/* Section A: Summary Cards */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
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
        <div className="rounded-xl border border-[#DBEAFE] bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-[#475569]">Overall Validation Status</p>
          <div className="mt-1.5">
            <Badge variant={overallStatus.variant}>{overallStatus.label}</Badge>
          </div>
        </div>
      </div>

      {/* Section B: Multiple Input Test Case Builder */}
      <Card
        title="Multiple Input Test Cases"
        subtitle="Configure normal, boundary, zero, negative, and max/edge inputs or upload a JSON/CSV test-case file"
        action={
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".json,.csv"
              className="hidden"
              onChange={handleUploadTestFile}
            />
            <Button
              type="button"
              variant="secondary"
              onClick={() => fileInputRef.current?.click()}
              className="text-xs py-1.5 px-3"
            >
              <Upload className="w-3.5 h-3.5" />
              Import File (.json/.csv)
            </Button>
            <Button type="button" variant="secondary" onClick={handleAutoGenerate} className="text-xs py-1.5 px-3">
              <Wand2 className="w-3.5 h-3.5" />
              Auto-Generate Cases
            </Button>
          </div>
        }
      >
        {fileUploadError && (
          <p className="mb-3 text-xs font-medium text-rose-700">{fileUploadError}</p>
        )}
        <div className="space-y-4">
          <form onSubmit={handleAddCustomCase} className="grid grid-cols-1 sm:grid-cols-12 gap-3">
            <select
              aria-label="Test Case Category"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              className="sm:col-span-2 rounded-xl border border-[#DBEAFE] bg-white px-3 py-2 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            >
              <option value="Normal">Normal</option>
              <option value="Boundary">Boundary</option>
              <option value="Zero">Zero</option>
              <option value="Negative">Negative</option>
              <option value="Max/Edge">Max / Edge</option>
            </select>

            <input
              type="text"
              value={newLabel}
              onChange={(e) => setNewLabel(e.target.value)}
              placeholder="Scenario description (e.g., Zero balance)"
              className="sm:col-span-4 rounded-xl border border-[#DBEAFE] bg-white px-3 py-2 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            />

            <input
              type="text"
              value={newInput}
              onChange={(e) => setNewInput(e.target.value)}
              placeholder="Input values (e.g., 750, 50000.00, 15)"
              className="sm:col-span-4 rounded-xl border border-[#DBEAFE] bg-white px-3 py-2 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            />

            <Button type="submit" variant="secondary" className="sm:col-span-2 text-xs">
              <Plus className="w-3.5 h-3.5" />
              Add Case
            </Button>
          </form>

          <div className="flex flex-wrap gap-2">
            {customCases.map((tc) => (
              <div
                key={tc.case_id}
                className="inline-flex items-center gap-2 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/70 px-3 py-1.5 text-xs"
              >
                <span className="font-mono font-bold text-[#0F172A]">{tc.case_id}</span>
                <Badge variant="info">{tc.category || 'Custom'}</Badge>
                <span className="font-mono text-[#475569]">{tc.input}</span>
                <button
                  type="button"
                  aria-label={`Remove ${tc.case_id}`}
                  onClick={() => handleRemoveCase(tc.case_id)}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </Card>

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
        {testResults.length === 0 ? (
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 p-6 text-center space-y-2">
            <Badge variant="pending">Not Executed</Badge>
            <p className="text-xs text-[#475569]">
              Equivalence tests have not been executed yet. Click &ldquo;Run Multiple Input Tests&rdquo; to execute both programs with identical inputs.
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
                        <td className="px-4 py-3 font-mono text-[#475569]">{tc.input || '—'}</td>
                        <td className="px-4 py-3 font-mono text-[#0F172A]">{tc.cobol_out ?? 'Not Executed'}</td>
                        <td className="px-4 py-3 font-mono text-[#0F172A]">{tc.java_out ?? 'Not Executed'}</td>
                        <td className="px-4 py-3 text-right">{getStatusBadge(tc.status)}</td>
                      </tr>

                      {isFailed && isExpanded && (
                        <tr key={`${tc.case_id}-diff`} className="bg-rose-50/80">
                          <td colSpan={5} className="px-4 py-3">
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

        {(semgrepSummary || repairLogs.length > 0) && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 px-4 py-2.5 text-xs">
            {semgrepSummary && (
              <div className="flex items-center gap-2">
                <span className="font-semibold text-[#0F172A]">Static Check:</span>
                <Badge variant="info">{semgrepSummary}</Badge>
              </div>
            )}
            {repairLogs.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-[#475569]">Repair Logs:</span>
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

      {/* Section C: Execution Time Comparison (Plotly Line Chart) */}
      <Card
        title="Execution Time Comparison"
        subtitle="Measured runtime comparison between original COBOL and converted Java"
        action={
          timingStats ? (
            <Badge variant="info">
              <Gauge className="w-3.5 h-3.5" />
              Median Execution Time Reduction: {timingStats.reductionPct}% ({timingStats.medianCobol}ms → {timingStats.medianJava}ms)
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
