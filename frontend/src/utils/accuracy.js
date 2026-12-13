/**
 * Compute overall and per-case Output Accuracy (%) from equivalence test results.
 */

export function formatAccuracyPercent(value) {
  if (typeof value !== 'number' || Number.isNaN(value)) return 'Not Executed';
  const clamped = Math.max(0, Math.min(100, value));
  return Number.isInteger(clamped) ? `${clamped}%` : `${clamped.toFixed(1)}%`;
}

export function computeOutputAccuracy(testResults = [], testsExecuted = false) {
  const safe = Array.isArray(testResults) ? testResults : [];
  const total = safe.length;
  const passed = safe.filter((t) => String(t?.status || '').toUpperCase() === 'PASS').length;
  if (!testsExecuted || total === 0) {
    return {
      label: 'Not Executed',
      percent: null,
      passed,
      total,
      subtext: 'Run equivalence tests to measure output accuracy',
    };
  }
  const pct = (passed / total) * 100;
  return {
    label: formatAccuracyPercent(pct),
    percent: pct,
    passed,
    total,
    subtext: `${passed} / ${total} outputs exact match`,
  };
}

export function computeCaseAccuracy(tc) {
  const status = String(tc?.status || '').toUpperCase();
  if (status === 'PASS') return '100%';
  const cobolOut = String(tc?.cobol_out ?? '').trim();
  const javaOut = String(tc?.java_out ?? '').trim();
  if (!cobolOut && !javaOut) return status === 'FAIL' ? '0%' : '—';
  if (cobolOut === javaOut) return '100%';
  const maxLen = Math.max(cobolOut.length, javaOut.length);
  if (maxLen === 0) return '0%';
  let matches = 0;
  const minLen = Math.min(cobolOut.length, javaOut.length);
  for (let i = 0; i < minLen; i += 1) {
    if (cobolOut[i] === javaOut[i]) matches += 1;
  }
  const rawPct = Math.min(99.9, (matches / maxLen) * 100);
  return `${rawPct.toFixed(1)}%`;
}
