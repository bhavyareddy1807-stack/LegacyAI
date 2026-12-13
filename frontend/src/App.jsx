import React, { useEffect, useRef, useState } from 'react';
import usePipeline from './hooks/usePipeline';
import LandingPage from './components/landing/LandingPage';
import LoginDashboard from './components/auth/LoginDashboard';
import Sidebar from './components/layout/Sidebar';
import ProfilePage from './components/profile/ProfilePage';
import UploadWorkspace from './components/workspace/UploadWorkspace';
import MigrationProcessing from './components/workspace/MigrationProcessing';
import CodeDiffViewer from './components/workspace/CodeDiffViewer';
import TestReport from './components/workspace/TestReport';
import MigrationReport from './components/workspace/MigrationReport';
import { Alert } from './components/ui/Alert';
import { ErrorBoundary } from './components/ui/ErrorBoundary';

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

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('legacyai_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [publicPage, setPublicPage] = useState('landing');
  const [targetLanguage, setTargetLanguage] = useState('Java');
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
    stepDurations,
    pipelineData,
    activeTrace,
    setActiveTrace,
    runPipeline,
    runEquivalenceTests,
  } = usePipeline();

  const cobolFileName =
    uploadedFiles[0]?.name || (pastedCobolCode.trim() ? 'pasted_program.cbl' : 'program.cbl');
  const javaFileName = toJavaFileName(cobolFileName);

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
      rules: pipelineData.rules,
      unsupportedConstructs: pipelineData.unsupportedConstructs,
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
    pipelineData.rules,
    pipelineData.unsupportedConstructs,
    pipelineData.testResults,
    pipelineData.testsExecuted,
    pipelineData.errors,
    pipelineData.warnings,
    pipelineData.findings,
  ]);

  // Public Pages: Landing Page -> Login Page
  if (!user) {
    if (publicPage === 'login') {
      return (
        <LoginDashboard
          onBackToLanding={() => setPublicPage('landing')}
          onLogin={(userData) => {
            setUser(userData);
            setCurrentView('upload');
          }}
        />
      );
    }
    return <LandingPage onNavigateLogin={() => setPublicPage('login')} />;
  }

  const handleUpdateUser = (updatedUser) => {
    setUser(updatedUser);
    try {
      localStorage.setItem('legacyai_user', JSON.stringify(updatedUser));
    } catch {
      // Ignore storage quota errors
    }
  };

  const handleStartMigration = () => {
    activeRunIdRef.current = `run-${Date.now()}`;
    runPipeline();
  };

  const handleLogout = () => {
    localStorage.removeItem('legacyai_user');
    setUser(null);
    setPublicPage('landing');
  };

  const cobolCode = typeof pipelineData?.cobolCode === "string" ? pipelineData.cobolCode : "";
  const javaCode = typeof pipelineData?.javaCode === "string" ? pipelineData.javaCode : "";
  const rules = Array.isArray(pipelineData?.rules) ? pipelineData.rules : [];
  const findings = Array.isArray(pipelineData?.findings) ? pipelineData.findings : [];
  const unsupportedConstructs = Array.isArray(pipelineData?.unsupportedConstructs) ? pipelineData.unsupportedConstructs : [];
  const testResults = Array.isArray(pipelineData?.testResults) ? pipelineData.testResults : [];
  const testsExecuted = Boolean(pipelineData?.testsExecuted);
  const traceability = Array.isArray(pipelineData?.traceability) ? pipelineData.traceability : [];
  const warnings = Array.isArray(pipelineData?.warnings) ? pipelineData.warnings : [];
  const errors = Array.isArray(pipelineData?.errors) ? pipelineData.errors : [];
  const semgrepSummary = pipelineData?.semgrepSummary || "";
  const repairLogs = Array.isArray(pipelineData?.repairLogs) ? pipelineData.repairLogs : [];

  return (
    <div className="min-h-screen bg-[#F0F6FF] text-[#0F172A] flex flex-col lg:flex-row">
      <Sidebar
        activeView={currentView}
        onSelectView={setCurrentView}
        user={user}
        onLogout={handleLogout}
      />

      <main className="flex-1 min-w-0 px-4 sm:px-6 lg:px-10 py-8 space-y-8 transition-opacity duration-200 motion-reduce:transition-none">
        <ErrorBoundary onReset={() => setCurrentView('upload')}>
        {currentView !== 'processing' && errors.length > 0 && (
          <Alert variant="error" title="Backend Execution Error">
            <ul className="list-disc pl-4 space-y-0.5">
              {errors.map((err, idx) => {
                const text = typeof err === 'string' ? err : JSON.stringify(err ?? '');
                return (
                  <li key={idx}>
                    {text.length > 400 ? `${text.slice(0, 400)}...` : text}
                  </li>
                );
              })}
            </ul>
          </Alert>
        )}

        {currentView !== 'processing' && warnings.length > 0 && (
          <Alert variant="warning" title="Migration Warnings">
            <ul className="list-disc pl-4 space-y-0.5">
              {warnings.map((warn, idx) => (
                <li key={idx}>{typeof warn === 'string' ? warn : JSON.stringify(warn ?? '')}</li>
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
            targetLanguage={targetLanguage}
            onTargetLanguageChange={setTargetLanguage}
            onStartMigration={handleStartMigration}
            isRunning={isRunning}
          />
        )}

        {currentView === 'processing' && (
          <MigrationProcessing
            fileName={cobolFileName}
            processingStatuses={processingStatuses}
            stepDurations={stepDurations}
            isRunning={isRunning}
            errors={errors}
            warnings={warnings}
            unsupportedConstructs={unsupportedConstructs}
            hasJavaCode={Boolean(javaCode)}
            onBackToUpload={() => setCurrentView('upload')}
            onGoToComparison={() => setCurrentView('comparison')}
          />
        )}

        {currentView === 'comparison' && (
          <CodeDiffViewer
            cobolCode={cobolCode}
            javaCode={javaCode}
            traceability={traceability}
            rules={rules}
            findings={findings}
            unsupportedConstructs={unsupportedConstructs}
            testResults={testResults}
            testsExecuted={testsExecuted}
            activeTrace={activeTrace}
            onSelectTrace={setActiveTrace}
            cobolFileName={cobolFileName}
            javaFileName={javaFileName}
          />
        )}

        {currentView === 'testing' && (
          <TestReport
            cobolCode={cobolCode}
            testResults={testResults}
            testsExecuted={testsExecuted}
            semgrepSummary={semgrepSummary}
            repairLogs={repairLogs}
            onRunEquivalenceTests={runEquivalenceTests}
            isTesting={isTesting}
          />
        )}

        {currentView === 'report' && (
          <MigrationReport
            cobolFileName={cobolFileName}
            javaFileName={javaFileName}
            javaCode={javaCode}
            rules={rules}
            unsupportedConstructs={unsupportedConstructs}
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

        {currentView === 'profile' && (
          <ProfilePage
            user={user}
            onUpdateUser={handleUpdateUser}
            history={history}
            onSelectHistoryRun={(runId) => {
              setSelectedHistoryId(runId);
              setCurrentView('report');
            }}
          />
        )}
        </ErrorBoundary>
      </main>
    </div>
  );
}
