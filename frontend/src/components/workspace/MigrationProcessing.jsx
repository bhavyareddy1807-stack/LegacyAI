import React from 'react';
import { CheckCircle2, Loader2, XCircle, Circle, ArrowLeft, ArrowRight } from 'lucide-react';
import { PROCESSING_STEPS } from '../../hooks/usePipeline';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Alert } from '../ui/Alert';

const STATUS_META = {
  pending: { label: 'Pending', badge: 'pending', Icon: Circle, iconClass: 'text-[#64748B]' },
  running: { label: 'In Progress', badge: 'running', Icon: Loader2, iconClass: 'text-[#4A8AB8] animate-spin' },
  completed: { label: 'Completed', badge: 'completed', Icon: CheckCircle2, iconClass: 'text-emerald-600' },
  failed: { label: 'Failed', badge: 'failed', Icon: XCircle, iconClass: 'text-rose-600' },
};

export function MigrationProcessing({
  processingStatuses = {},
  isRunning = false,
  errors = [],
  warnings = [],
  onBackToUpload = () => {},
  onGoToComparison = () => {},
  hasJavaCode = false,
}) {
  const completedCount = PROCESSING_STEPS.filter(
    (s) => processingStatuses[s.id] === 'completed'
  ).length;
  const progressPercent = Math.round((completedCount / PROCESSING_STEPS.length) * 100);

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="text-center">
        <h1 className="text-2xl font-bold text-[#26364B]">
          Migration Processing
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Converting COBOL business logic into Java and preparing equivalence validation.
        </p>
      </div>

      {errors.length > 0 && (
        <Alert variant="error" title="Backend Execution Error">
          <ul className="list-disc pl-4 space-y-1">
            {errors.map((err, idx) => (
              <li key={idx}>{err}</li>
            ))}
          </ul>
        </Alert>
      )}

      {warnings.length > 0 && (
        <Alert variant="warning" title="Analysis Warnings">
          <ul className="list-disc pl-4 space-y-1">
            {warnings.map((warn, idx) => (
              <li key={idx}>{warn}</li>
            ))}
          </ul>
        </Alert>
      )}

      <Card
        title="Pipeline Progress"
        subtitle={`${completedCount} of ${PROCESSING_STEPS.length} stages completed`}
        action={
          <Badge variant={errors.length > 0 ? 'failed' : isRunning ? 'running' : 'completed'}>
            {progressPercent}%
          </Badge>
        }
      >
        {/* Progress Bar */}
        <div className="w-full h-2.5 rounded-full bg-[#F5F8FC] border border-[#E2EAF2] overflow-hidden mb-6">
          <div
            className={`h-full transition-all duration-300 ${
              errors.length > 0 ? 'bg-rose-500' : 'bg-[#4A8AB8]'
            }`}
            style={{ width: `${progressPercent}%` }}
          />
        </div>

        {/* 6 Real-Time Processing Stages */}
        <ul className="space-y-3">
          {PROCESSING_STEPS.map((step, index) => {
            const status = processingStatuses[step.id] || 'pending';
            const meta = STATUS_META[status] || STATUS_META.pending;
            const Icon = meta.Icon;

            return (
              <li
                key={step.id}
                className={`flex items-center justify-between rounded-xl border px-4 py-3 transition-colors ${
                  status === 'running'
                    ? 'border-[#4A8AB8] bg-[#83D6E5]/10'
                    : status === 'completed'
                      ? 'border-emerald-200 bg-emerald-50/40'
                      : status === 'failed'
                        ? 'border-rose-200 bg-rose-50/50'
                        : 'border-[#E2EAF2] bg-[#F5F8FC]/60'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Icon className={`w-4 h-4 shrink-0 ${meta.iconClass}`} />
                  <span className="text-sm font-medium text-[#26364B]">
                    {index + 1}. {step.label}
                  </span>
                </div>
                <Badge variant={meta.badge}>{meta.label}</Badge>
              </li>
            );
          })}
        </ul>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-[#E2EAF2]">
          <Button type="button" variant="secondary" onClick={onBackToUpload}>
            <ArrowLeft className="w-4 h-4" />
            Back to Upload
          </Button>
          {hasJavaCode && (
            <Button type="button" variant="deep" onClick={onGoToComparison}>
              <span>View Code Comparison</span>
              <ArrowRight className="w-4 h-4" />
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}

export default MigrationProcessing;
