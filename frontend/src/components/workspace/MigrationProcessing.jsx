import React from 'react';
import {
  CheckCircle2,
  Loader2,
  XCircle,
  Circle,
  ArrowLeft,
  ArrowRight,
  AlertTriangle,
} from 'lucide-react';
import { PROCESSING_STEPS } from '../../hooks/usePipeline';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Alert } from '../ui/Alert';

const STATUS_META = {
  pending: { label: 'Pending', badge: 'pending', Icon: Circle, iconClass: 'text-[#64748B]' },
  running: { label: 'In Progress', badge: 'running', Icon: Loader2, iconClass: 'text-[#2563EB] animate-spin' },
  completed: { label: 'Completed', badge: 'completed', Icon: CheckCircle2, iconClass: 'text-emerald-600' },
  failed: { label: 'Failed', badge: 'failed', Icon: XCircle, iconClass: 'text-rose-600' },
};

export function MigrationProcessing({
  fileName = 'program.cbl',
  processingStatuses = {},
  stepDurations = {},
  isRunning = false,
  errors = [],
  warnings = [],
  unsupportedConstructs = [],
  onBackToUpload = () => {},
  onGoToComparison = () => {},
  hasJavaCode = false,
}) {
  const safeErrors = Array.isArray(errors) ? errors : [];
  const safeWarnings = Array.isArray(warnings) ? warnings : [];
  const safeStatuses = processingStatuses && typeof processingStatuses === 'object' ? processingStatuses : {};
  const toSafeText = (val) => (typeof val === 'string' ? val : JSON.stringify(val ?? ''));

  const completedCount = PROCESSING_STEPS.filter(
    (s) => safeStatuses[s.id] === 'completed'
  ).length;
  const inProgressCount = PROCESSING_STEPS.filter(
    (s) => safeStatuses[s.id] === 'running'
  ).length;
  const pendingCount = PROCESSING_STEPS.filter(
    (s) => (safeStatuses[s.id] || 'pending') === 'pending'
  ).length;
  const progressPercent = Math.round((completedCount / PROCESSING_STEPS.length) * 100);

  const activeStepObj = PROCESSING_STEPS.find(
    (s) => safeStatuses[s.id] === 'running'
  );
  const currentActivityMessage = safeErrors.length > 0
    ? 'Pipeline halted due to an execution error.'
    : activeStepObj
      ? activeStepObj.description || activeStepObj.label
      : completedCount === PROCESSING_STEPS.length
        ? 'All pipeline stages completed.'
        : 'Ready to start migration.';

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-[#0F172A]">
          Migration Processing
        </h1>
        <p className="mt-1 text-sm text-[#475569]">
          Converting COBOL business logic into Java and preparing equivalence validation.
        </p>
      </div>

      {safeErrors.length > 0 && (
        <Alert variant="error" title="Backend Execution Error">
          <ul className="list-disc pl-4 space-y-1">
            {safeErrors.map((err, idx) => {
              const text = toSafeText(err);
              return (
                <li key={idx}>
                  {text.length > 400 ? `${text.slice(0, 400)}...` : text}
                </li>
              );
            })}
          </ul>
        </Alert>
      )}

      {safeWarnings.length > 0 && (
        <Alert variant="warning" title="Analysis Warnings">
          <ul className="list-disc pl-4 space-y-1">
            {safeWarnings.map((warn, idx) => (
              <li key={idx}>{toSafeText(warn)}</li>
            ))}
          </ul>
        </Alert>
      )}

      {/* Horizontal Stage Indicator */}
      <Card title="Pipeline Stages" subtitle="Real-time stage progression">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {PROCESSING_STEPS.map((step, index) => {
            const status = processingStatuses[step.id] || 'pending';
            const pillClass =
              status === 'completed'
                ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                : status === 'running'
                  ? 'border-[#2563EB] bg-blue-50 text-[#2563EB]'
                  : status === 'failed'
                    ? 'border-rose-300 bg-rose-50 text-rose-700'
                    : 'border-slate-200 bg-slate-50 text-[#64748B]';

            return (
              <div
                key={step.id}
                className={`rounded-xl border px-3 py-2.5 text-center transition-all duration-200 ${pillClass}`}
              >
                <div className="text-[11px] font-bold">
                  {index + 1}. {step.label}
                </div>
                <div className="mt-1 text-[10px] uppercase tracking-wider font-semibold">
                  {status === 'running' ? 'Active' : status}
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Main Two-Column Layout: Stage Cards + Right-Side Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-8">
          <Card
            title="Pipeline Progress"
            subtitle={`${completedCount} of ${PROCESSING_STEPS.length} stages completed`}
            action={
              <Badge variant={errors.length > 0 ? 'failed' : isRunning ? 'running' : 'completed'}>
                {progressPercent}%
              </Badge>
            }
          >
            <div className="w-full h-2.5 rounded-full bg-[#F0F6FF] border border-[#DBEAFE] overflow-hidden mb-6">
              <div
                className={`h-full transition-all duration-300 motion-reduce:transition-none ${
                  errors.length > 0 ? 'bg-rose-500' : 'bg-[#2563EB]'
                }`}
                style={{ width: `${progressPercent}%` }}
              />
            </div>

            <ul className="space-y-3">
              {PROCESSING_STEPS.map((step, index) => {
                const status = processingStatuses[step.id] || 'pending';
                const meta = STATUS_META[status] || STATUS_META.pending;
                const Icon = meta.Icon;
                const durationMs = stepDurations[step.id];

                return (
                  <li
                    key={step.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3.5 transition-all duration-200 ${
                      status === 'running'
                        ? 'border-[#2563EB] bg-blue-50/70'
                        : status === 'completed'
                          ? 'border-emerald-200 bg-emerald-50/40'
                          : status === 'failed'
                            ? 'border-rose-200 bg-rose-50/50'
                            : 'border-[#DBEAFE] bg-[#F0F6FF]/50'
                    }`}
                  >
                    <div className="flex items-start gap-3">
                      <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${meta.iconClass}`} />
                      <div>
                        <div className="text-sm font-semibold text-[#0F172A]">
                          {index + 1}. {step.label}
                        </div>
                        <div className="text-xs text-[#475569] mt-0.5">{step.description}</div>
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {typeof durationMs === 'number' && (
                        <span className="font-mono text-[11px] text-[#475569]">
                          {durationMs} ms
                        </span>
                      )}
                      <Badge variant={meta.badge}>{meta.label}</Badge>
                    </div>
                  </li>
                );
              })}
            </ul>

            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-[#DBEAFE]">
              <Button type="button" variant="secondary" onClick={onBackToUpload}>
                <ArrowLeft className="w-4 h-4" />
                Back to Upload
              </Button>
              <Button
                type="button"
                variant="primary"
                disabled={!hasJavaCode || isRunning}
                onClick={onGoToComparison}
              >
                <span>View Code Comparison</span>
                <ArrowRight className="w-4 h-4" />
              </Button>
            </div>
          </Card>
        </div>

        {/* Right-Side Summary Card */}
        <div className="lg:col-span-4 space-y-6">
          <Card title="Execution Summary" subtitle="Live session status">
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between py-1.5 border-b border-[#DBEAFE]">
                <span className="text-[#475569]">Overall Progress</span>
                <span className="font-bold text-[#2563EB]">{progressPercent}%</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-[#DBEAFE]">
                <span className="text-[#475569]">File Name</span>
                <span className="font-mono font-semibold text-[#0F172A]">{fileName}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-[#DBEAFE]">
                <span className="text-[#475569]">Total Stages</span>
                <span className="font-semibold text-[#0F172A]">{PROCESSING_STEPS.length}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-[#DBEAFE]">
                <span className="text-[#475569]">Completed Stages</span>
                <span className="font-semibold text-emerald-700">{completedCount}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-[#DBEAFE]">
                <span className="text-[#475569]">In-Progress Stages</span>
                <span className="font-semibold text-[#2563EB]">{inProgressCount}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-[#DBEAFE]">
                <span className="text-[#475569]">Pending Stages</span>
                <span className="font-semibold text-[#475569]">{pendingCount}</span>
              </div>
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-3 mt-2">
                <span className="block text-[10px] font-bold uppercase tracking-wider text-[#475569] mb-1">
                  Current Activity
                </span>
                <p className="text-xs text-[#0F172A] leading-relaxed">
                  {currentActivityMessage}
                </p>
              </div>
            </div>
          </Card>
        </div>
      </div>

      {/* Unsupported COBOL Syntax Detection */}
      {unsupportedConstructs.length > 0 && (
        <Card
          title="Unsupported COBOL Syntax Detection"
          subtitle="Constructs requiring manual review or special precision handling"
          action={
            <Badge variant="warning">
              <AlertTriangle className="w-3.5 h-3.5" />
              {unsupportedConstructs.length} Detected
            </Badge>
          }
        >
          <ul className="space-y-3">
            {unsupportedConstructs.map((item) => (
              <li
                key={item.id}
                className="rounded-xl border border-amber-200 bg-amber-50/40 p-4 space-y-1.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-[#0F172A]">
                    {item.construct} — Line {item.line}
                  </span>
                  <Badge variant={item.severity === 'CRITICAL' ? 'critical' : 'warning'}>
                    {item.severity}
                  </Badge>
                </div>
                <pre className="rounded-lg border border-amber-200/80 bg-white px-3 py-1.5 font-mono text-[11px] text-[#0F172A] overflow-x-auto">
                  {item.statement}
                </pre>
                <p className="text-[#475569]">
                  <span className="font-semibold text-[#0F172A]">Reason: </span>
                  {item.reason}
                </p>
                <p className="text-[#0F172A]">
                  <span className="font-semibold text-[#2563EB]">Suggested Action: </span>
                  {item.suggestion}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

export default MigrationProcessing;
