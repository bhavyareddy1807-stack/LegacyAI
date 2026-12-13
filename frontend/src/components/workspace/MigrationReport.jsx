import React from 'react';
import { jsPDF } from 'jspdf';
import {
  Download,
  FileText,
  CheckCircle2,
  AlertTriangle,
  Clock,
  History,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { computeOutputAccuracy } from '../../utils/accuracy';

function downloadTextFile(filename, content, mimeType = 'text/plain;charset=utf-8') {
  const blob = new Blob([content || ''], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function deriveReportStatus(run) {
  const testResults = run.testResults || [];
  const testsExecuted = Boolean(run.testsExecuted);
  const errors = run.errors || [];
  const totalTests = testResults.length;
  const passedTests = testResults.filter((t) => t.status === 'PASS').length;
  const failedTests = testResults.filter((t) => t.status === 'FAIL').length;

  if (errors.length > 0 || failedTests > 0) {
    return {
      validationStatus: 'Validation Needs Attention',
      variant: 'failed',
      Icon: AlertTriangle,
      totalTests,
      passedTests,
      failedTests,
    };
  }

  if (testsExecuted && totalTests > 0 && passedTests === totalTests) {
    return {
      validationStatus: 'Validation Successful',
      variant: 'success',
      Icon: CheckCircle2,
      totalTests,
      passedTests,
      failedTests,
    };
  }

  return {
    validationStatus: 'Pending Validation',
    variant: 'pending',
    Icon: Clock,
    totalTests,
    passedTests,
    failedTests,
  };
}

export function MigrationReport({
  cobolFileName = 'program.cbl',
  javaFileName = 'MigratedProgram.java',
  javaCode = '',
  rules = [],
  unsupportedConstructs = [],
  testResults = [],
  testsExecuted = false,
  errors = [],
  warnings = [],
  findings = [],
  history = [],
  selectedHistoryId = null,
  onSelectHistory = () => {},
}) {
  const activeRun =
    history.find((item) => item.id === selectedHistoryId) || {
      cobolFileName,
      javaFileName,
      javaCode,
      rules,
      unsupportedConstructs,
      testResults,
      testsExecuted,
      errors,
      warnings,
      findings,
      timestamp: new Date().toISOString(),
    };

  const {
    validationStatus,
    variant: validationVariant,
    Icon: ValidationIcon,
    totalTests,
    passedTests,
    failedTests,
  } = deriveReportStatus(activeRun);

  const activeErrors = activeRun.errors || [];
  const activeWarnings = activeRun.warnings || [];
  const activeFindings = activeRun.findings || [];
  const activeRules = activeRun.rules || [];
  const activeUnsupported = activeRun.unsupportedConstructs || [];
  const activeTests = activeRun.testResults || [];
  const outputAccuracy = computeOutputAccuracy(activeTests, activeRun.testsExecuted);
  const timedTests = activeTests.filter(
    (t) => typeof t.cobol_time_ms === 'number' && typeof t.java_time_ms === 'number'
  );
  const avgCobolMs = timedTests.length
    ? (timedTests.reduce((s, t) => s + t.cobol_time_ms, 0) / timedTests.length).toFixed(1)
    : null;
  const avgJavaMs = timedTests.length
    ? (timedTests.reduce((s, t) => s + t.java_time_ms, 0) / timedTests.length).toFixed(1)
    : null;

  const overallMigrationStatus =
    activeErrors.length > 0
      ? 'Migration Failed'
      : activeRun.javaCode
        ? 'Java Code Generated'
        : 'Not Executed';

  const equivalenceSummary =
    !activeRun.testsExecuted || totalTests === 0
      ? 'Pending Validation — Run equivalence tests to verify behavioral parity.'
      : failedTests === 0
        ? `All ${totalTests} executed test cases produced identical COBOL and Java outputs.`
        : `${failedTests} of ${totalTests} test cases showed output differences requiring review.`;

  const handleDownloadPdf = () => {
    const doc = new jsPDF({ unit: 'pt', format: 'a4' });
    const pageWidth = doc.internal.pageSize.getWidth();
    let y = 0;

    // Deep-blue header banner
    doc.setFillColor(30, 58, 138);
    doc.rect(0, 0, pageWidth, 84, 'F');
    doc.setTextColor(255, 255, 255);
    doc.setFontSize(20);
    doc.text('Legacy AI — Migration & Validation Report', 40, 38);
    doc.setFontSize(10);
    doc.text('Turning Legacy Complexity into Modern Simplicity.', 40, 58);

    y = 112;
    doc.setTextColor(15, 23, 42);
    doc.setFontSize(13);
    doc.text('1. Migration Metadata', 40, y);
    y += 18;

    doc.setFontSize(10);
    const metadataLines = [
      `Original COBOL File: ${activeRun.cobolFileName}`,
      `Generated Java File: ${activeRun.javaFileName}`,
      `Overall Migration Status: ${overallMigrationStatus}`,
      `Final Validation Status: ${validationStatus}`,
      `Total Test Cases: ${activeRun.testsExecuted ? totalTests : 'Not Executed'}`,
      `Passed Test Cases: ${activeRun.testsExecuted ? passedTests : 'Not Executed'}`,
      `Failed Test Cases: ${activeRun.testsExecuted ? failedTests : 'Not Executed'}`,
      `Output Accuracy: ${outputAccuracy.label} (${outputAccuracy.subtext})`,
    ];

    metadataLines.forEach((line) => {
      doc.text(line, 48, y);
      y += 16;
    });

    y += 10;
    doc.setFontSize(13);
    doc.text('2. Functional Equivalence Summary', 40, y);
    y += 16;
    doc.setFontSize(10);
    const wrappedEq = doc.splitTextToSize(equivalenceSummary, pageWidth - 88);
    doc.text(wrappedEq, 48, y);
    y += wrappedEq.length * 14 + 12;

    doc.setFontSize(13);
    doc.text('3. Test Execution Breakdown', 40, y);
    y += 18;
    doc.setFontSize(9.5);

    if (activeTests.length === 0) {
      doc.text('Not Executed — No behavioral equivalence tests have been run yet.', 48, y);
      y += 18;
    } else {
      activeTests.forEach((tc) => {
        if (y > 760) {
          doc.addPage();
          y = 48;
        }
        const row = `${tc.case_id} | ${tc.label || 'Case'} | Status: ${tc.status} | COBOL: ${tc.cobol_out ?? '-'} | Java: ${tc.java_out ?? '-'}`;
        const wrappedRow = doc.splitTextToSize(row, pageWidth - 88);
        doc.text(wrappedRow, 48, y);
        y += wrappedRow.length * 13 + 4;
      });
    }

    y += 10;
    if (y > 740) {
      doc.addPage();
      y = 48;
    }
    doc.setFontSize(13);
    doc.text('4. Review Findings & Warnings', 40, y);
    y += 18;
    doc.setFontSize(9.5);

    if (activeWarnings.length === 0 && activeFindings.length === 0 && activeUnsupported.length === 0) {
      doc.text('No warnings, unsupported constructs, or code review differences detected.', 48, y);
    } else {
      activeUnsupported.forEach((u) => {
        const lines = doc.splitTextToSize(`[UNSUPPORTED L${u.line}] ${u.construct}: ${u.statement} — ${u.reason}`, pageWidth - 88);
        doc.text(lines, 48, y);
        y += lines.length * 13 + 4;
      });
      activeWarnings.forEach((w) => {
        const lines = doc.splitTextToSize(`[WARNING] ${w}`, pageWidth - 88);
        doc.text(lines, 48, y);
        y += lines.length * 13 + 4;
      });
      activeFindings.forEach((f) => {
        const lines = doc.splitTextToSize(`[${f.severity}] ${f.message}`, pageWidth - 88);
        doc.text(lines, 48, y);
        y += lines.length * 13 + 4;
      });
    }

    const pdfName = `${(activeRun.cobolFileName || 'migration').replace(/\.[^.]+$/, '')}_report.pdf`;
    doc.save(pdfName);
  };

  const handleDownloadDockerBundle = () => {
    const className = (activeRun.javaFileName || 'MigratedProgram.java').replace(/\.java$/, '');
    const bundleContent = [
      '# Legacy AI — Ready-to-Build Deployment Package (Dockerfile + pom.xml)',
      '',
      '=== Dockerfile ===',
      'FROM eclipse-temurin:21-jdk-alpine AS build',
      'WORKDIR /app',
      'COPY pom.xml .',
      'COPY src ./src',
      'RUN apk add --no-cache maven && mvn -B -DskipTests clean package',
      '',
      'FROM eclipse-temurin:21-jre-alpine',
      'WORKDIR /app',
      'COPY --from=build /app/target/*.jar app.jar',
      'EXPOSE 8080',
      'ENTRYPOINT ["java", "-jar", "app.jar"]',
      '',
      '=== pom.xml ===',
      '<project xmlns="http://maven.apache.org/POM/4.0.0"',
      '         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"',
      '         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 http://maven.apache.org/xsd/maven-4.0.0.xsd">',
      '  <modelVersion>4.0.0</modelVersion>',
      '  <groupId>com.legacyai.modernized</groupId>',
      `  <artifactId>${className.toLowerCase()}</artifactId>`,
      '  <version>1.0.0</version>',
      '  <properties>',
      '    <maven.compiler.source>17</maven.compiler.source>',
      '    <maven.compiler.target>17</maven.compiler.target>',
      '    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>',
      '  </properties>',
      '  <dependencies>',
      '    <dependency>',
      '      <groupId>org.springframework.boot</groupId>',
      '      <artifactId>spring-boot-starter-web</artifactId>',
      '      <version>3.3.5</version>',
      '    </dependency>',
      '    <dependency>',
      '      <groupId>org.springframework.boot</groupId>',
      '      <artifactId>spring-boot-starter-data-jpa</artifactId>',
      '      <version>3.3.5</version>',
      '    </dependency>',
      '  </dependencies>',
      '</project>',
    ].join('\n');

    downloadTextFile('legacy-ai-build-docker-bundle.txt', bundleContent);
  };

  return (
    <div className="space-y-8 max-w-6xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-[#0F172A]">Final Migration Report</h1>
        <p className="mt-1 text-sm text-[#475569]">
          Review upload history, inspect the executive migration report preview, and download formatted PDF or Java artifacts.
        </p>
      </div>

      {/* 1. Upload & Process History */}
      <Card
        title="Upload & Process History"
        subtitle="Click any past upload or migration run to load it into the report preview"
        action={
          <Badge variant="info">
            <History className="w-3 h-3" />
            {history.length} Record{history.length === 1 ? '' : 's'}
          </Badge>
        }
      >
        {history.length === 0 ? (
          <p className="text-xs text-[#475569]">
            No uploaded files or migration runs recorded in this browser yet.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-[#DBEAFE]">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#DBEAFE] bg-[#F0F6FF] text-[#0F172A]">
                  <th className="px-4 py-2.5 font-semibold">Timestamp</th>
                  <th className="px-4 py-2.5 font-semibold">COBOL File</th>
                  <th className="px-4 py-2.5 font-semibold">Java File</th>
                  <th className="px-4 py-2.5 font-semibold">Test Pass / Fail</th>
                  <th className="px-4 py-2.5 text-right font-semibold">Validation Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DBEAFE] bg-white">
                {history.map((item) => {
                  const statusInfo = deriveReportStatus(item);
                  const isSelected = item.id === selectedHistoryId;
                  return (
                    <tr
                      key={item.id}
                      onClick={() => onSelectHistory(item.id)}
                      className={`cursor-pointer transition-colors ${
                        isSelected ? 'bg-blue-50' : 'hover:bg-[#F0F6FF]/60'
                      }`}
                    >
                      <td className="px-4 py-2.5 text-[#475569]">
                        {new Date(item.timestamp).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-mono font-semibold text-[#0F172A]">
                        {item.cobolFileName}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#0F172A]">
                        {item.javaFileName}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#475569]">
                        {item.testsExecuted
                          ? `${statusInfo.passedTests} PASS / ${statusInfo.failedTests} FAIL`
                          : 'Not Executed'}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <Badge variant={statusInfo.variant}>{statusInfo.validationStatus}</Badge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* 2. Migration Report Preview */}
      <section className="rounded-2xl border border-blue-200 bg-white shadow-sm overflow-hidden">
        {/* Deep-blue Executive Banner */}
        <div className="bg-gradient-to-r from-[#1E3A8A] to-[#1D4ED8] text-white px-6 py-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold tracking-tight">
              Legacy AI — Migration Report Preview
            </h2>
            <p className="text-xs text-blue-100 mt-0.5">
              Turning Legacy Complexity into Modern Simplicity.
            </p>
          </div>
          <Badge variant={validationVariant} className="bg-white/95">
            <ValidationIcon className="w-3.5 h-3.5" />
            {validationStatus}
          </Badge>
        </div>

        <div className="p-6 space-y-6">
          {/* File & Execution Metadata */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
              <p className="text-xs font-medium text-[#475569]">Original COBOL File</p>
              <p className="mt-1 font-mono text-sm font-semibold text-[#0F172A]">
                {activeRun.cobolFileName}
              </p>
            </div>

            <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
              <p className="text-xs font-medium text-[#475569]">Generated Java File</p>
              <p className="mt-1 font-mono text-sm font-semibold text-[#0F172A]">
                {activeRun.javaFileName}
              </p>
            </div>

            <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
              <p className="text-xs font-medium text-[#475569]">Overall Migration Status</p>
              <p className="mt-1 text-sm font-semibold text-[#0F172A]">
                {overallMigrationStatus}
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-4">
              <p className="text-xs font-medium text-emerald-700">Output Accuracy</p>
              <p className="mt-1 text-xl font-bold text-emerald-700">{outputAccuracy.label}</p>
              <p className="mt-0.5 text-[11px] text-emerald-700/80">{outputAccuracy.subtext}</p>
            </div>

            <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
              <p className="text-xs font-medium text-[#475569]">Total Test Cases</p>
              <p className="mt-1 text-xl font-bold text-[#0F172A]">
                {activeRun.testsExecuted ? totalTests : 'Not Executed'}
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-4">
              <p className="text-xs font-medium text-emerald-700">Passed Test Cases</p>
              <p className="mt-1 text-xl font-bold text-emerald-700">
                {activeRun.testsExecuted ? passedTests : 'Not Executed'}
              </p>
            </div>

            <div className="rounded-xl border border-rose-200 bg-rose-50/50 p-4">
              <p className="text-xs font-medium text-rose-700">Failed Test Cases</p>
              <p className="mt-1 text-xl font-bold text-rose-700">
                {activeRun.testsExecuted ? failedTests : 'Not Executed'}
              </p>
            </div>
          </div>

          {/* Functional Equivalence & Extracted Rules Summary */}
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/40 p-4 space-y-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
              <FileText className="w-4 h-4 text-[#2563EB]" />
              <span>Functional Equivalence, Business Rules &amp; Execution Timing</span>
            </div>
            <p className="text-xs text-[#475569] leading-relaxed">{equivalenceSummary}</p>
            {avgCobolMs && avgJavaMs && (
              <p className="text-xs text-[#0F172A]">
                <span className="font-semibold">Measured Execution Timing:</span> COBOL avg {avgCobolMs} ms vs Java avg {avgJavaMs} ms.
              </p>
            )}
            {activeRules.length > 0 && (
              <div className="pt-1">
                <span className="text-xs font-semibold text-[#0F172A]">Extracted Business Rules ({activeRules.length}):</span>
                <ul className="list-disc pl-5 text-xs text-[#475569] space-y-0.5 mt-1">
                  {activeRules.map((r) => (
                    <li key={r.id}>
                      <span className="font-semibold text-[#0F172A]">{r.id} ({r.paragraph}):</span> {r.description}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {activeUnsupported.length > 0 && (
              <div className="pt-2">
                <span className="text-xs font-semibold text-[#0F172A]">
                  Unsupported COBOL Constructs ({activeUnsupported.length}):
                </span>
                <ul className="list-disc pl-5 text-xs text-amber-800 space-y-1 mt-1">
                  {activeUnsupported.map((u) => (
                    <li key={u.id}>
                      <span className="font-semibold">Line {u.line} ({u.construct}):</span>{' '}
                      <code className="font-mono">{u.statement}</code> — {u.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {(activeWarnings.length > 0 || activeFindings.length > 0) && (
              <ul className="list-disc pl-5 text-xs text-[#0F172A] space-y-1 pt-1">
                {activeWarnings.map((w, idx) => (
                  <li key={`w-${idx}`}>Warning: {w}</li>
                ))}
                {activeFindings.map((f, idx) => (
                  <li key={`f-${idx}`}>
                    [{f.severity}] {f.message}
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Test Results Summary Table inside Preview */}
          {activeTests.length > 0 && (
            <div className="overflow-x-auto rounded-xl border border-[#DBEAFE]">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#DBEAFE] bg-[#F0F6FF] text-[#0F172A]">
                    <th className="px-3.5 py-2 font-semibold">Case ID</th>
                    <th className="px-3.5 py-2 font-semibold">Description</th>
                    <th className="px-3.5 py-2 font-semibold">COBOL Output</th>
                    <th className="px-3.5 py-2 font-semibold">Java Output</th>
                    <th className="px-3.5 py-2 text-right font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#DBEAFE]">
                  {activeTests.map((tc) => (
                    <tr key={tc.case_id}>
                      <td className="px-3.5 py-2 font-mono font-semibold text-[#0F172A]">
                        {tc.case_id}
                      </td>
                      <td className="px-3.5 py-2 text-[#475569]">{tc.label || 'Case'}</td>
                      <td className="px-3.5 py-2 font-mono text-[#0F172A]">{tc.cobol_out ?? '—'}</td>
                      <td className="px-3.5 py-2 font-mono text-[#0F172A]">{tc.java_out ?? '—'}</td>
                      <td className="px-3.5 py-2 text-right">
                        <Badge variant={tc.status === 'PASS' ? 'pass' : 'fail'}>
                          {tc.status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* 3. Download Formatted PDF & Java */}
          <div className="flex flex-wrap items-center gap-3 pt-4 border-t border-[#DBEAFE]">
            <Button type="button" variant="primary" onClick={handleDownloadPdf}>
              <Download className="w-4 h-4" />
              Download Report (PDF)
            </Button>

            <Button
              type="button"
              variant="secondary"
              disabled={!activeRun.javaCode}
              onClick={() => downloadTextFile(activeRun.javaFileName, activeRun.javaCode)}
            >
              <Download className="w-4 h-4" />
              Download Java (.java)
            </Button>

            <Button
              type="button"
              variant="secondary"
              onClick={handleDownloadDockerBundle}
            >
              <Download className="w-4 h-4" />
              Download Build &amp; Docker Bundle
            </Button>
          </div>
        </div>
      </section>
    </div>
  );
}

export default MigrationReport;
