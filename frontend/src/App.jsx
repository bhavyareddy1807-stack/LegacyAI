import React, { useEffect, useRef, useState } from 'react';
import usePipeline from './hooks/usePipeline';
import LoginDashboard from './components/auth/LoginDashboard';
import Navbar from './components/layout/Navbar';
import UploadWorkspace from './components/workspace/UploadWorkspace';
import MigrationProcessing from './components/workspace/MigrationProcessing';
import CodeDiffViewer from './components/workspace/CodeDiffViewer';
import BusinessRules from './components/workspace/BusinessRules';
import ReviewFindings from './components/workspace/ReviewFindings';
import TestReport from './components/workspace/TestReport';
import MigrationReport from './components/workspace/MigrationReport';
import { Alert } from './components/ui/Alert';

const HISTORY_STORAGE_KEY = 'legacyai_migration_history';

function toJavaFileName(cobolName) {
  if (!cobolName) return 'MigratedProgram.java';
  const base = cobolName.replace(/\.[^.]+$/, '');
  const pascal = base
    .split(/[_-\s]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join('');
  return `${pascal || 'MigratedProgram'}.java`;
}

function loadHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null, errorInfo: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    this.setState({ error, errorInfo });
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#F0F6FF] p-8 flex items-center justify-center">
          <div className="max-w-2xl w-full rounded-2xl border border-rose-200 bg-white p-6 shadow-sm space-y-4">
            <h1 className="text-lg font-bold text-rose-700">
              UI Render Error
            </h1>
            <p className="text-sm text-[#0F172A] font-mono bg-rose-50 border border-rose-200 rounded-lg p-3">
              {this.state.error?.message || String(this.state.error || 'Unknown render error')}
            </p>
            {(this.state.error?.stack || this.state.errorInfo?.componentStack) && (
              <pre className="text-xs text-[#475569] bg-slate-50 border border-slate-200 rounded-lg p-3 overflow-auto max-h-64">
                {this.state.error?.stack || ''}
                {this.state.errorInfo?.componentStack || ''}
              </pre>
            )}
            <button
              type="button"
              onClick={() => this.setState({ hasError: false, error: null, errorInfo: null })}
              className="rounded-lg bg-[#2563EB] px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
            >
              Recover &amp; Return
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  return (
    <ErrorBoundary>
      <AppContent />
    </ErrorBoundary>
  );
}

function AppContent() {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('legacyai_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [activeNavTab, setActiveNavTab] = useState('upload');
  const [history, setHistory] = useState(loadHistory);
  const [selectedHistoryId, setSelectedHistoryId] = useState(null);
  const activeRunIdRef = useRef(null);

  const {
    uploadedFiles,
    setUploadedFiles,
    pastedCobolCode,
    setPastedCobolCode,
    currentView,
    setCurrentView,
    isRunning,
    isTesting,
    processingStatuses,
    pipelineData,
    activeTrace,
    setActiveTrace,
    runPipeline,
    runEquivalenceTests,
    runRepairAndRetest,
  } = usePipeline();

  const cobolFileName =
    uploadedFiles[0]?.name || (pastedCobolCode.trim() ? 'pasted_program.cbl' : 'program.cbl');
  const javaFileName = toJavaFileName(cobolFileName);

  // Persist current migration run into localStorage history whenever results update
  useEffect(() => {
    if (!activeRunIdRef.current) return;
    const runId = activeRunIdRef.current;
    const hasOutcome =
      Boolean(pipelineData.javaCode) ||
      pipelineData.errors.length > 0 ||
      pipelineData.testsExecuted;

    if (!hasOutcome) return;

    const record = {
      id: runId,
      timestamp: new Date().toISOString(),
      cobolFileName,
      javaFileName,
      javaCode: pipelineData.javaCode,
      testResults: pipelineData.testResults,
      testsExecuted: pipelineData.testsExecuted,
      errors: pipelineData.errors,
      warnings: pipelineData.warnings,
      findings: pipelineData.findings,
    };

    setHistory((prev) => {
      const idx = prev.findIndex((item) => item.id === runId);
      const next =
        idx >= 0
          ? prev.map((item) => (item.id === runId ? record : item))
          : [record, ...prev].slice(0, 20);
      try {
        localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage quota errors
      }
      return next;
    });
    setSelectedHistoryId(runId);
  }, [
    cobolFileName,
    javaFileName,
    pipelineData.javaCode,
    pipelineData.testResults,
    pipelineData.testsExecuted,
    pipelineData.errors,
    pipelineData.warnings,
    pipelineData.findings,
  ]);

  if (!user) {
    return (
      <LoginDashboard
        onLogin={(userData) => {
          setUser(userData);
          setCurrentView('upload');
          setActiveNavTab('upload');
        }}
      />
    );
  }

  const handleUpdateUser = (updatedUser) => {
    setUser(updatedUser);
    try {
      localStorage.setItem('legacyai_user', JSON.stringify(updatedUser));
    } catch {
      // Ignore storage quota errors
    }
  };

  const handleSelectTab = (tabId, view) => {
    setActiveNavTab(tabId);
    setCurrentView(view);
  };

  const handleStartMigration = () => {
    activeRunIdRef.current = `run-${Date.now()}`;
    runPipeline();
  };

  const handleLogout = () => {
    localStorage.removeItem('legacyai_user');
    setUser(null);
  };

  const cobolCode = typeof pipelineData?.cobolCode === 'string' ? pipelineData.cobolCode : '';
  const javaCode = typeof pipelineData?.javaCode === 'string' ? pipelineData.javaCode : '';
  const rules = Array.isArray(pipelineData?.rules) ? pipelineData.rules : [];
  const risks = Array.isArray(pipelineData?.risks) ? pipelineData.risks : [];
  const findings = Array.isArray(pipelineData?.findings) ? pipelineData.findings : [];
  const testResults = Array.isArray(pipelineData?.testResults) ? pipelineData.testResults : [];
  const testsExecuted = Boolean(pipelineData?.testsExecuted);
  const cobolExecStatus = pipelineData?.cobolExecStatus || 'Not Executed';
  const javaExecStatus = pipelineData?.javaExecStatus || 'Not Executed';
  const comparisonStatus = pipelineData?.comparisonStatus || 'Pending Validation';
  const traceability = Array.isArray(pipelineData?.traceability) ? pipelineData.traceability : [];
  const warnings = Array.isArray(pipelineData?.warnings) ? pipelineData.warnings : [];
  const errors = Array.isArray(pipelineData?.errors) ? pipelineData.errors : [];
  const semgrepSummary = typeof pipelineData?.semgrepSummary === 'string' ? pipelineData.semgrepSummary : '';
  const repairLogs = Array.isArray(pipelineData?.repairLogs) ? pipelineData.repairLogs : [];

  const effectiveTab =
    currentView === 'processing'
      ? 'upload'
      : activeNavTab === 'home' && currentView === 'upload'
        ? 'home'
        : currentView;

  const sessionFileCount = Math.max(
    uploadedFiles.length + (pastedCobolCode.trim() ? 1 : 0),
    history.length
  );

  return (
    <div className="min-h-screen bg-[#F0F6FF] text-[#0F172A] flex flex-col">
      <Navbar
        activeTab={effectiveTab}
        onSelectTab={handleSelectTab}
        user={user}
        onUpdateUser={handleUpdateUser}
        sessionFileCount={sessionFileCount}
        onLogout={handleLogout}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
        {(!isRunning || currentView !== 'processing') && errors.length > 0 && (
          <Alert variant="error" title="Backend Execution Error">
            <ul className="list-disc pl-4 space-y-0.5">
              {errors.map((err, idx) => (
                <li key={idx}>{err}</li>
              ))}
            </ul>
          </Alert>
        )}

        {currentView !== 'processing' && warnings.length > 0 && (
          <Alert variant="warning" title="Migration Warnings">
            <ul className="list-disc pl-4 space-y-0.5">
              {warnings.map((warn, idx) => (
                <li key={idx}>{warn}</li>
              ))}
            </ul>
          </Alert>
        )}

        {currentView === 'upload' && (
          <UploadWorkspace
            uploadedFiles={uploadedFiles}
            onFilesChange={setUploadedFiles}
            pastedCobolCode={pastedCobolCode}
            onPastedCodeChange={setPastedCobolCode}
            onStartMigration={handleStartMigration}
            isRunning={isRunning}
          />
        )}

        {currentView === 'processing' && (
          <MigrationProcessing
            processingStatuses={processingStatuses}
            isRunning={isRunning}
            errors={errors}
            warnings={warnings}
            hasJavaCode={Boolean(javaCode)}
            onBackToUpload={() => handleSelectTab('upload', 'upload')}
            onGoToComparison={() => handleSelectTab('comparison', 'comparison')}
          />
        )}

        {currentView === 'comparison' && (
          <div className="space-y-8">
            <CodeDiffViewer
              cobolCode={cobolCode}
              javaCode={javaCode}
              traceability={traceability}
              activeTrace={activeTrace}
              onSelectTrace={setActiveTrace}
              cobolFileName={cobolFileName}
              javaFileName={javaFileName}
            />

            {(rules.length > 0 || risks.length > 0 || findings.length > 0) && (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 items-start">
                <BusinessRules
                  rules={rules}
                  risks={risks}
                  traceability={traceability}
                  activeTrace={activeTrace}
                  onSelectTrace={setActiveTrace}
                />
                <ReviewFindings
                  findings={findings}
                  activeTrace={activeTrace}
                  onSelectTrace={setActiveTrace}
                />
              </div>
            )}

            <TestReport
              testResults={testResults}
              testsExecuted={testsExecuted}
              cobolExecStatus={cobolExecStatus}
              javaExecStatus={javaExecStatus}
              comparisonStatus={comparisonStatus}
              semgrepSummary={semgrepSummary}
              repairLogs={repairLogs}
              errors={errors}
              onRunEquivalenceTests={runEquivalenceTests}
              onRepairAndRetest={runRepairAndRetest}
              isTesting={isTesting}
            />
          </div>
        )}

        {currentView === 'testing' && (
          <TestReport
            testResults={testResults}
            testsExecuted={testsExecuted}
            cobolExecStatus={cobolExecStatus}
            javaExecStatus={javaExecStatus}
            comparisonStatus={comparisonStatus}
            semgrepSummary={semgrepSummary}
            repairLogs={repairLogs}
            errors={errors}
            onRunEquivalenceTests={runEquivalenceTests}
            onRepairAndRetest={runRepairAndRetest}
            isTesting={isTesting}
          />
        )}

        {currentView === 'report' && (
          <MigrationReport
            cobolFileName={cobolFileName}
            javaFileName={javaFileName}
            javaCode={javaCode}
            testResults={testResults}
            testsExecuted={testsExecuted}
            errors={errors}
            warnings={warnings}
            findings={findings}
            history={history}
            selectedHistoryId={selectedHistoryId}
            onSelectHistory={setSelectedHistoryId}
          />
        )}
      </main>
    </div>
  );
}
