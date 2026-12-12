import { useState, useCallback } from 'react';
import { runStage } from '../api/client';

export const STAGE_ORDER = ['discovery', 'extraction', 'migration', 'review', 'testing'];

export const PROCESSING_STEPS = [
  { id: 'read_source', label: 'Reading COBOL source.', stage: 'discovery' },
  { id: 'analyze_structure', label: 'Analyzing program structure.', stage: 'discovery' },
  { id: 'extract_logic', label: 'Extracting business logic.', stage: 'extraction' },
  { id: 'generate_java', label: 'Generating Java code.', stage: 'migration' },
  { id: 'prepare_tests', label: 'Preparing test cases.', stage: 'review' },
  { id: 'validate_outputs', label: 'Validating program outputs.', stage: 'testing' },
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

function normalizeRules(rules) {
  const list = Array.isArray(rules)
    ? rules
    : Array.isArray(rules?.items)
      ? rules.items
      : [];

  return list.map((rule, idx) => {
    const rawLines = rule?.cobol_lines ?? rule?.lines ?? rule?.line;
    return {
      ...rule,
      id: rule?.id || rule?.rule_id || `R${idx + 1}`,
      paragraph: rule?.paragraph || rule?.cobol_paragraph || 'MAIN',
      risk: rule?.risk || rule?.severity || 'LOW',
      description: rule?.description || rule?.summary || rule?.rule_summary || '',
      cobol_lines: normalizeLineRange(rawLines) || rawLines,
    };
  });
}

function normalizeRisks(risks, riskRadar) {
  const list = Array.isArray(risks)
    ? risks
    : Array.isArray(riskRadar?.findings)
      ? riskRadar.findings
      : [];

  return list.map((risk, idx) => ({
    ...risk,
    id: risk?.id || risk?.risk_id || `RISK-${idx + 1}`,
    category: risk?.category || risk?.type || risk?.title || 'Risk',
    severity: risk?.severity || risk?.risk || 'LOW',
    line: risk?.line ?? risk?.cobol_line ?? null,
  }));
}

function normalizeTraceability(entries = []) {
  if (!Array.isArray(entries)) return [];
  return entries.map((entry) => ({
    ...entry,
    cobol_lines: normalizeLineRange(entry?.cobol_lines) || entry?.cobol_lines,
    java_lines: normalizeLineRange(entry?.java_lines) || entry?.java_lines,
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
  const [activeStage, setActiveStage] = useState('discovery');
  const [pipelineData, setPipelineData] = useState(INITIAL_PIPELINE_DATA);
  const [activeTrace, setActiveTrace] = useState(INITIAL_TRACE);

  const clearTrace = useCallback(() => {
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
    if (!response || typeof response !== 'object') return;
    setPipelineData((prev) => {
      const normalizedTrace =
        Array.isArray(response.traceability) && response.traceability.length > 0
          ? normalizeTraceability(response.traceability)
          : prev.traceability;

      const respWarnings = Array.isArray(response.warnings) ? response.warnings : [];
      const respErrors = Array.isArray(response.errors) ? response.errors : [];

      const next = {
        ...prev,
        warnings: [...prev.warnings, ...respWarnings],
        errors: [...prev.errors, ...respErrors],
        traceability: normalizedTrace,
      };

      const d = response.data && typeof response.data === 'object' ? response.data : {};
      if (stage === 'discovery') {
        next.discovery = d;
      } else if (stage === 'extraction') {
        const extractedCobol = Array.isArray(d.cobol_code)
          ? d.cobol_code.join('\n')
          : typeof d.cobol_code === 'string'
            ? d.cobol_code
            : '';
        next.cobolCode = extractedCobol || prev.cobolCode;
        next.rules = d.rules ? normalizeRules(d.rules) : prev.rules;
        if (d.risks || d.risk_radar) {
          next.risks = normalizeRisks(d.risks, d.risk_radar);
        }
      } else if (stage === 'migration') {
        next.javaCode = Array.isArray(d.java_code)
          ? d.java_code.join('\n')
          : typeof d.java_code === 'string' && d.java_code
            ? d.java_code
            : prev.javaCode;
      } else if (stage === 'review') {
        next.findings = Array.isArray(d.findings) ? d.findings : prev.findings;
      } else if (stage === 'semgrep') {
        const findingsList = Array.isArray(d.semgrep_findings) ? d.semgrep_findings : [];
        next.semgrepSummary =
          typeof d.semgrep_summary === 'string'
            ? d.semgrep_summary
            : `${findingsList.length} Semgrep finding(s)`;
      } else if (stage === 'testing') {
        const results = Array.isArray(d.test_results) ? d.test_results : [];
        const total = d.total ?? results.length;
        const passed = d.passed ?? results.filter((t) => t?.status === 'PASS').length;
        const failed = d.failed ?? Math.max(0, total - passed);
        const didExecute = total > 0;
        next.testResults = results;
        next.passedTests = passed;
        next.totalTests = total;
        next.testsExecuted = didExecute;
        next.cobolExecStatus =
          d.cobol_status || (didExecute ? 'Executed' : response.success ? 'Executed' : 'Execution Failed');
        next.javaExecStatus =
          d.java_status || (didExecute ? 'Executed' : response.success ? 'Executed' : 'Execution Failed');
        next.comparisonStatus = !didExecute
          ? 'Not Executed'
          : failed === 0 && passed === total
            ? 'PASS'
            : 'FAIL';
        next.semgrepSummary =
          typeof d.semgrep_summary === 'string'
            ? d.semgrep_summary
            : Array.isArray(d.semgrep_findings)
              ? `${d.semgrep_findings.length} Semgrep finding(s)`
              : prev.semgrepSummary;
        next.repairLogs = Array.isArray(d.repair_logs) ? d.repair_logs : prev.repairLogs;
      }
      return next;
    });
  }, []);

  const runSelfHealLoop = useCallback(
    async (basePayload, initialJava, initialTestRes) => {
      let currentJava = initialJava;
      let currentRes = initialTestRes;
      let attempt = 0;
      const maxAttempts = 2;

      const hasTestFailure = (res) =>
        !res?.success ||
        (typeof res?.data?.failed === 'number' && res.data.failed > 0);

      const collectErrorText = (res) => {
        const parts = [];
        if (Array.isArray(res?.errors) && res.errors.length > 0) {
          parts.push(...res.errors.map(String));
        }
        const results = Array.isArray(res?.data?.test_results) ? res.data.test_results : [];
        const failedCases = results.filter((t) => t?.status && t.status !== 'PASS');
        if (failedCases.length > 0) {
          for (const tc of failedCases) {
            parts.push(
              `${tc.case_id || 'TEST'} ${tc.status}: expected=${JSON.stringify(tc.cobol_out ?? '')} actual=${JSON.stringify(tc.java_out ?? '')}`
            );
          }
        }
        return parts.join('\n');
      };

      while (
        hasTestFailure(currentRes) &&
        attempt < maxAttempts &&
        currentJava &&
        currentJava.trim().length > 0
      ) {
        const testErrText = collectErrorText(currentRes);
        const repairRes = await runStage(
          'repair',
          {
            ...basePayload,
            java_code: currentJava,
            test_errors: testErrText,
            attempt_count: attempt,
          },
          false
        );

        const repairedJava = Array.isArray(repairRes?.data?.java_code)
          ? repairRes.data.java_code.join('\n')
          : typeof repairRes?.data?.java_code === 'string'
            ? repairRes.data.java_code
            : '';

        if (!repairRes?.success || !repairedJava.trim()) {
          break;
        }

        attempt += 1;
        currentJava = repairedJava;
        const note = repairRes?.data?.repair_note || `Auto-repair attempt ${attempt}`;
        setPipelineData((prev) => ({
          ...prev,
          javaCode: currentJava,
          repairLogs: [...prev.repairLogs, `Attempt ${attempt}: ${note}`],
        }));

        currentRes = await runStage(
          'testing',
          { ...basePayload, java_code: currentJava },
          false
        );
      }

      return currentRes;
    },
    []
  );

  // Step 6: Testing (Validating program outputs) with bounded self-heal
  const runTestingWithHeal = useCallback(
    async (basePayload, javaCode) => {
      const firstRes = await runStage(
        'testing',
        javaCode ? { ...basePayload, java_code: javaCode } : basePayload,
        false
      );
      const hasFailures =
        !firstRes?.success ||
        (typeof firstRes?.data?.failed === 'number' && firstRes.data.failed > 0);
      if (!hasFailures || !javaCode) {
        return firstRes;
      }
      return runSelfHealLoop(basePayload, javaCode, firstRes);
    },
    [runSelfHealLoop]
  );

  const runPipeline = useCallback(async () => {
    const payload = buildPayload();
    const initialCobol = payload.cobol_code || '';

    setIsRunning(true);
    setCurrentView('processing');
    setStageStatuses(INITIAL_STAGE_STATUSES);
    setProcessingStatuses({
      ...INITIAL_PROCESSING_STATUSES,
      read_source: 'running',
    });
    setPipelineData({
      ...INITIAL_PIPELINE_DATA,
      cobolCode: initialCobol,
    });
    setActiveTrace(INITIAL_TRACE);

    // Phase 1: Launch Structure Analysis (discovery), Rule Extraction (extraction),
    // and Java Code Generation (migration) concurrently via Promise.allSettled,
    // updating each stage card the exact millisecond its promise settles.
    setActiveStage('migration');
    setStageStatuses((prev) => ({
      ...prev,
      discovery: 'running',
      extraction: 'running',
      migration: 'running',
    }));
    setProcessingStatuses((prev) => ({
      ...prev,
      read_source: 'completed',
      analyze_structure: 'running',
      extract_logic: 'running',
      generate_java: 'running',
    }));

    const discoveryPromise = runStage('discovery', payload, false).then((res) => {
      const status = resolveStageStatus(res);
      setStageStatuses((prev) => ({ ...prev, discovery: status }));
      setProcessingStatuses((prev) => ({
        ...prev,
        analyze_structure: !res?.success || status === 'failed' ? 'failed' : 'completed',
      }));
      mergeStageResponse('discovery', res);
      return res;
    });

    const extractionPromise = runStage('extraction', payload, false).then((res) => {
      const status = resolveStageStatus(res);
      setStageStatuses((prev) => ({ ...prev, extraction: status }));
      setProcessingStatuses((prev) => ({
        ...prev,
        extract_logic: !res?.success || status === 'failed' ? 'failed' : 'completed',
      }));
      mergeStageResponse('extraction', res);
      return res;
    });

    const migrationPromise = runStage('migration', payload, false).then((res) => {
      const status = resolveStageStatus(res);
      setStageStatuses((prev) => ({ ...prev, migration: status }));
      setProcessingStatuses((prev) => ({
        ...prev,
        generate_java: !res?.success || status === 'failed' ? 'failed' : 'completed',
      }));
      mergeStageResponse('migration', res);
      return res;
    });

    const [, , migrationSettled] = await Promise.allSettled([
      discoveryPromise,
      extractionPromise,
      migrationPromise,
    ]);

    const migrationRes =
      migrationSettled.status === 'fulfilled' ? migrationSettled.value : null;
    const migrationStatus = resolveStageStatus(migrationRes);
    const generatedJava = Array.isArray(migrationRes?.data?.java_code)
      ? migrationRes.data.java_code.join('\n')
      : migrationRes?.data?.java_code || '';

    if (!migrationRes?.success || migrationStatus === 'failed' || !generatedJava.trim()) {
      setIsRunning(false);
      return;
    }

    const stagePayload = { ...payload, java_code: generatedJava };

    // Phase 2: As soon as Java code is available, fire Code Review, Equivalence Testing
    // (with bounded self-heal), and Semgrep Security Scan concurrently via Promise.allSettled.
    setActiveStage('testing');
    setStageStatuses((prev) => ({ ...prev, review: 'running', testing: 'running' }));
    setProcessingStatuses((prev) => ({
      ...prev,
      prepare_tests: 'running',
      validate_outputs: 'running',
    }));

    const reviewPromise = runStage('review', stagePayload, false).then((res) => {
      const status = resolveStageStatus(res);
      setStageStatuses((prev) => ({ ...prev, review: status }));
      setProcessingStatuses((prev) => ({
        ...prev,
        prepare_tests: !res?.success || status === 'failed' ? 'failed' : 'completed',
      }));
      mergeStageResponse('review', res);
      return res;
    });

    const testingPromise = runTestingWithHeal(payload, generatedJava).then((res) => {
      const status = resolveStageStatus(res);
      setStageStatuses((prev) => ({ ...prev, testing: status }));
      setProcessingStatuses((prev) => ({
        ...prev,
        validate_outputs: !res?.success || status === 'failed' ? 'failed' : 'completed',
      }));
      mergeStageResponse('testing', res);
      return res;
    });

    const semgrepPromise = runStage('semgrep', stagePayload, false).then((res) => {
      mergeStageResponse('semgrep', res);
      return res;
    });

    await Promise.allSettled([reviewPromise, testingPromise, semgrepPromise]);

    setIsRunning(false);
    // Automatically navigate to Code Comparison once parallel review, testing & scan settle
    setCurrentView('comparison');
  }, [buildPayload, mergeStageResponse, runTestingWithHeal]);

  const runEquivalenceTests = useCallback(async () => {
    const payload = buildPayload();
    setIsTesting(true);
    setStageStatuses((prev) => ({ ...prev, testing: 'running' }));
    const testingRes = await runTestingWithHeal(payload, pipelineData.javaCode);
    const testingStatus = resolveStageStatus(testingRes);
    setStageStatuses((prev) => ({ ...prev, testing: testingStatus }));
    mergeStageResponse('testing', testingRes);
    setIsTesting(false);
    return testingRes;
  }, [buildPayload, mergeStageResponse, pipelineData.javaCode, runTestingWithHeal]);

  const runRepairAndRetest = useCallback(async () => {
    const payload = buildPayload();
    if (!pipelineData.javaCode) return null;
    setIsTesting(true);
    setStageStatuses((prev) => ({ ...prev, testing: 'running' }));
    const initialErrs = {
      success: false,
      errors: pipelineData.errors,
    };
    const testingRes = await runSelfHealLoop(payload, pipelineData.javaCode, initialErrs);
    const testingStatus = resolveStageStatus(testingRes);
    setStageStatuses((prev) => ({ ...prev, testing: testingStatus }));
    mergeStageResponse('testing', testingRes);
    setIsTesting(false);
    return testingRes;
  }, [buildPayload, mergeStageResponse, pipelineData.errors, pipelineData.javaCode, runSelfHealLoop]);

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
    activeStage,
    setActiveStage,
    pipelineData,
    activeTrace,
    setActiveTrace,
    clearTrace,
    runPipeline,
    runEquivalenceTests,
    runRepairAndRetest,
  };
}

export default usePipeline;
