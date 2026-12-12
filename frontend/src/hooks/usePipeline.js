import { useState, useCallback } from 'react';
import { runStage } from '../api/client';
import { detectUnsupportedCobolConstructs } from '../utils/cobolAnalysis';

export const STAGE_ORDER = ['discovery', 'extraction', 'migration', 'review', 'testing'];

export const PROCESSING_STEPS = [
  { id: 'read_source', label: 'Read Source', description: 'Reading and validating COBOL input source.', stage: 'discovery' },
  { id: 'analyze_structure', label: 'Analyze Structure', description: 'Parsing divisions, paragraphs, and copybook dependencies.', stage: 'discovery' },
  { id: 'extract_logic', label: 'Extract Logic', description: 'Extracting business rules and detecting unsupported syntax.', stage: 'extraction' },
  { id: 'generate_java', label: 'Generate Java', description: 'Synthesizing Java classes while preserving decimal precision.', stage: 'migration' },
  { id: 'prepare_tests', label: 'Prepare Tests', description: 'Running static code review and preparing equivalence cases.', stage: 'review' },
  { id: 'validate_outputs', label: 'Validate Outputs', description: 'Executing COBOL and Java to compare behavioural parity.', stage: 'testing' },
];

const INITIAL_PROCESSING_STATUSES = {
  read_source: 'pending',
  analyze_structure: 'pending',
  extract_logic: 'pending',
  generate_java: 'pending',
  prepare_tests: 'pending',
  validate_outputs: 'pending',
};

const INITIAL_STAGE_STATUSES = {
  discovery: 'pending',
  extraction: 'pending',
  migration: 'pending',
  review: 'pending',
  testing: 'pending',
};

const INITIAL_PIPELINE_DATA = {
  discovery: null,
  cobolCode: '',
  javaCode: '',
  rules: [],
  risks: [],
  findings: [],
  testResults: [],
  passedTests: 0,
  totalTests: 0,
  testsExecuted: false,
  cobolExecStatus: 'Not Executed',
  javaExecStatus: 'Not Executed',
  comparisonStatus: 'Pending Validation',
  semgrepSummary: '',
  repairLogs: [],
  unsupportedConstructs: [],
  traceability: [],
  warnings: [],
  errors: [],
};

const INITIAL_TRACE = {
  cobolLines: null,
  javaLines: null,
  ruleId: null,
  label: null,
};

/**
 * Normalizes line ranges from either array ([20, 28]) or string ("20-28") format
 * into a [start, end] integer tuple for CodeDiffViewer.
 */
export function normalizeLineRange(range) {
  if (Array.isArray(range) && range.length > 0) {
    const start = Number.parseInt(range[0], 10);
    const end = Number.parseInt(range[1] ?? range[0], 10);
    if (!Number.isNaN(start) && !Number.isNaN(end)) {
      return [start, end];
    }
    return null;
  }

  if (typeof range === 'string') {
    const matches = range.match(/\d+/g);
    if (matches && matches.length > 0) {
      const start = Number.parseInt(matches[0], 10);
      const end = Number.parseInt(matches[1] ?? matches[0], 10);
      if (!Number.isNaN(start) && !Number.isNaN(end)) {
        return [start, end];
      }
    }
  }

  if (typeof range === 'number' && !Number.isNaN(range)) {
    return [range, range];
  }

  return null;
}

function normalizeRules(rules = []) {
  return rules.map((rule) => ({
    ...rule,
    cobol_lines: normalizeLineRange(rule.cobol_lines) || rule.cobol_lines,
  }));
}

function normalizeTraceability(entries = []) {
  return entries.map((entry) => ({
    ...entry,
    cobol_lines: normalizeLineRange(entry.cobol_lines) || entry.cobol_lines,
    java_lines: normalizeLineRange(entry.java_lines) || entry.java_lines,
  }));
}

function resolveStageStatus(response) {
  if (!response?.success || response.status === 'failed') {
    return 'failed';
  }
  if (response.status === 'warning' || (response.warnings && response.warnings.length > 0)) {
    return 'warning';
  }
  return response.status || 'completed';
}

export function usePipeline() {
  const [repoPath, setRepoPath] = useState('../samples');
  const [fileName, setFileName] = useState('');
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [pastedCobolCode, setPastedCobolCode] = useState('');
  const [currentView, setCurrentView] = useState('upload');
  const [isRunning, setIsRunning] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [stageStatuses, setStageStatuses] = useState(INITIAL_STAGE_STATUSES);
  const [processingStatuses, setProcessingStatuses] = useState(INITIAL_PROCESSING_STATUSES);
  const [stepDurations, setStepDurations] = useState({});
  const [activeStage, setActiveStage] = useState('discovery');
  const [pipelineData, setPipelineData] = useState(INITIAL_PIPELINE_DATA);
  const [activeTrace, setActiveTrace] = useState(INITIAL_TRACE);

  const clearTrace = useCallback(() => {
    setActiveTrace(INITIAL_TRACE);
  }, []);

  const resetWorkspace = useCallback(() => {
    setUploadedFiles([]);
    setPastedCobolCode('');
    setFileName('');
    setStageStatuses(INITIAL_STAGE_STATUSES);
    setProcessingStatuses(INITIAL_PROCESSING_STATUSES);
    setStepDurations({});
    setPipelineData(INITIAL_PIPELINE_DATA);
    setActiveTrace(INITIAL_TRACE);
  }, []);

  const buildPayload = useCallback(() => {
    const primaryFile = uploadedFiles[0];
    const effectiveFileName =
      primaryFile?.name || fileName || (pastedCobolCode.trim() ? 'pasted_program.cbl' : '');
    const effectiveCobol =
      pastedCobolCode.trim() ||
      uploadedFiles.map((f) => f.content).filter(Boolean).join('\n');

    return {
      repo_path: repoPath,
      file_name: effectiveFileName,
      cobol_code: effectiveCobol || undefined,
      files: uploadedFiles.map((f) => ({ name: f.name, content: f.content })),
    };
  }, [repoPath, fileName, uploadedFiles, pastedCobolCode]);

  const mergeStageResponse = useCallback((stage, response) => {
    setPipelineData((prev) => {
      const normalizedTrace =
        response.traceability && response.traceability.length > 0
          ? normalizeTraceability(response.traceability)
          : prev.traceability;

      const next = {
        ...prev,
        warnings: [...prev.warnings, ...(response.warnings || [])],
        errors: [...prev.errors, ...(response.errors || [])],
        traceability: normalizedTrace,
      };

      const d = response.data || {};
      if (stage === 'discovery') {
        next.discovery = d;
      } else if (stage === 'extraction') {
        const extractedCobol = Array.isArray(d.cobol_code)
          ? d.cobol_code.join('\n')
          : d.cobol_code;
        next.cobolCode = extractedCobol || prev.cobolCode;
        next.rules = d.rules ? normalizeRules(d.rules) : prev.rules;
        next.risks = d.risks || prev.risks;
      } else if (stage === 'migration') {
        next.javaCode = Array.isArray(d.java_code)
          ? d.java_code.join('\n')
          : d.java_code || prev.javaCode;
      } else if (stage === 'review') {
        next.findings = d.findings || prev.findings;
      } else if (stage === 'testing') {
        const results = d.test_results || [];
        const total = d.total ?? results.length;
        const passed = d.passed ?? results.filter((t) => t.status === 'PASS').length;
        next.testResults = results;
        next.passedTests = passed;
        next.totalTests = total;
        next.testsExecuted = response.success && total > 0;
        next.cobolExecStatus = response.success ? 'Executed' : 'Execution Failed';
        next.javaExecStatus = response.success ? 'Executed' : 'Execution Failed';
        next.comparisonStatus = !response.success
          ? 'Not Executed'
          : total === 0
            ? 'Pending Validation'
            : passed === total
              ? 'PASS'
              : 'FAIL';
        next.semgrepSummary = d.semgrep_summary || prev.semgrepSummary;
        next.repairLogs = d.repair_logs || prev.repairLogs;
      }
      return next;
    });
  }, []);

  const runPipeline = useCallback(async () => {
    const payload = buildPayload();
    const initialCobol = payload.cobol_code || '';

    setIsRunning(true);
    setCurrentView('processing');
    setStageStatuses(INITIAL_STAGE_STATUSES);
    setStepDurations({});
    setProcessingStatuses({
      ...INITIAL_PROCESSING_STATUSES,
      read_source: 'running',
    });
    setPipelineData({
      ...INITIAL_PIPELINE_DATA,
      cobolCode: initialCobol,
    });
    setActiveTrace(INITIAL_TRACE);

    const recordDuration = (stepId, startMs) => {
      const elapsed = Math.max(1, Math.round(performance.now() - startMs));
      setStepDurations((prev) => ({ ...prev, [stepId]: elapsed }));
    };

    // Step 1 & 2: Discovery (Read Source + Analyze Structure)
    const tDiscovery = performance.now();
    setActiveStage('discovery');
    setStageStatuses((prev) => ({ ...prev, discovery: 'running' }));
    setProcessingStatuses((prev) => ({ ...prev, read_source: 'completed', analyze_structure: 'running' }));
    recordDuration('read_source', tDiscovery);
    const discoveryRes = await runStage('discovery', payload, false);
    const discoveryStatus = resolveStageStatus(discoveryRes);
    setStageStatuses((prev) => ({ ...prev, discovery: discoveryStatus }));
    mergeStageResponse('discovery', discoveryRes);

    const detectedUnsupported = detectUnsupportedCobolConstructs(initialCobol);
    if (detectedUnsupported.length > 0) {
      setPipelineData((prev) => ({
        ...prev,
        unsupportedConstructs: detectedUnsupported,
        warnings: [
          ...prev.warnings,
          ...detectedUnsupported.map(
            (item) => `Line ${item.line} (${item.construct}): ${item.reason}`
          ),
        ],
      }));
    }

    if (!discoveryRes.success || discoveryStatus === 'failed') {
      recordDuration('analyze_structure', tDiscovery);
      setProcessingStatuses((prev) => ({ ...prev, analyze_structure: 'failed' }));
      setIsRunning(false);
      return;
    }
    recordDuration('analyze_structure', tDiscovery);
    setProcessingStatuses((prev) => ({ ...prev, analyze_structure: 'completed', extract_logic: 'running' }));

    // Step 3: Extraction (Extract Logic)
    const tExtraction = performance.now();
    setActiveStage('extraction');
    setStageStatuses((prev) => ({ ...prev, extraction: 'running' }));
    const extractionRes = await runStage('extraction', payload, false);
    const extractionStatus = resolveStageStatus(extractionRes);
    setStageStatuses((prev) => ({ ...prev, extraction: extractionStatus }));
    mergeStageResponse('extraction', extractionRes);

    if (!extractionRes.success || extractionStatus === 'failed') {
      recordDuration('extract_logic', tExtraction);
      setProcessingStatuses((prev) => ({ ...prev, extract_logic: 'failed' }));
      setIsRunning(false);
      return;
    }
    recordDuration('extract_logic', tExtraction);
    setProcessingStatuses((prev) => ({ ...prev, extract_logic: 'completed', generate_java: 'running' }));

    // Step 4: Migration (Generate Java)
    const tMigration = performance.now();
    setActiveStage('migration');
    setStageStatuses((prev) => ({ ...prev, migration: 'running' }));
    const migrationRes = await runStage('migration', payload, false);
    const migrationStatus = resolveStageStatus(migrationRes);
    setStageStatuses((prev) => ({ ...prev, migration: migrationStatus }));
    mergeStageResponse('migration', migrationRes);

    if (!migrationRes.success || migrationStatus === 'failed') {
      recordDuration('generate_java', tMigration);
      setProcessingStatuses((prev) => ({ ...prev, generate_java: 'failed' }));
      setIsRunning(false);
      return;
    }
    recordDuration('generate_java', tMigration);
    setProcessingStatuses((prev) => ({ ...prev, generate_java: 'completed', prepare_tests: 'running' }));

    // Step 5: Review / Prepare Tests
    const tReview = performance.now();
    setActiveStage('review');
    setStageStatuses((prev) => ({ ...prev, review: 'running' }));
    const reviewRes = await runStage('review', payload, false);
    const reviewStatus = resolveStageStatus(reviewRes);
    setStageStatuses((prev) => ({ ...prev, review: reviewStatus }));
    mergeStageResponse('review', reviewRes);

    if (!reviewRes.success || reviewStatus === 'failed') {
      recordDuration('prepare_tests', tReview);
      setProcessingStatuses((prev) => ({ ...prev, prepare_tests: 'failed' }));
      setIsRunning(false);
      return;
    }
    recordDuration('prepare_tests', tReview);
    setProcessingStatuses((prev) => ({ ...prev, prepare_tests: 'completed', validate_outputs: 'running' }));

    // Step 6: Testing (Validate Outputs)
    const tTesting = performance.now();
    setActiveStage('testing');
    setStageStatuses((prev) => ({ ...prev, testing: 'running' }));
    const testingRes = await runStage('testing', payload, false);
    const testingStatus = resolveStageStatus(testingRes);
    setStageStatuses((prev) => ({ ...prev, testing: testingStatus }));
    mergeStageResponse('testing', testingRes);
    recordDuration('validate_outputs', tTesting);

    setProcessingStatuses((prev) => ({
      ...prev,
      validate_outputs: !testingRes.success || testingStatus === 'failed' ? 'failed' : 'completed',
    }));

    setIsRunning(false);
  }, [buildPayload, mergeStageResponse]);

  const runEquivalenceTests = useCallback(
    async (customTestCases = []) => {
      const payload = {
        ...buildPayload(),
        ...(Array.isArray(customTestCases) && customTestCases.length > 0
          ? { test_cases: customTestCases }
          : {}),
      };
      setIsTesting(true);
      setStageStatuses((prev) => ({ ...prev, testing: 'running' }));
      const testingRes = await runStage('testing', payload, false);
      const testingStatus = resolveStageStatus(testingRes);
      setStageStatuses((prev) => ({ ...prev, testing: testingStatus }));
      mergeStageResponse('testing', testingRes);
      setIsTesting(false);
      return testingRes;
    },
    [buildPayload, mergeStageResponse]
  );

  return {
    repoPath,
    setRepoPath,
    fileName,
    setFileName,
    uploadedFiles,
    setUploadedFiles,
    pastedCobolCode,
    setPastedCobolCode,
    currentView,
    setCurrentView,
    isRunning,
    isTesting,
    stageStatuses,
    processingStatuses,
    stepDurations,
    activeStage,
    setActiveStage,
    pipelineData,
    activeTrace,
    setActiveTrace,
    clearTrace,
    resetWorkspace,
    runPipeline,
    runEquivalenceTests,
  };
}

export default usePipeline;
