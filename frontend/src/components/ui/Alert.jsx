import { AlertTriangle, XCircle, Info } from 'lucide-react';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

const ALERT_STYLES = {
  error: {
    container: 'border-rose-200 bg-rose-50 text-rose-700',
    Icon: XCircle,
  },
  warning: {
    container: 'border-amber-200 bg-amber-50 text-amber-800',
    Icon: AlertTriangle,
  },
  info: {
    container: 'border-[#DBEAFE] bg-[#F0F6FF] text-[#0F172A]',
    Icon: Info,
  },
};

export function Alert({ variant = 'warning', title, children, className }) {
  const config = ALERT_STYLES[variant] || ALERT_STYLES.warning;
  const Icon = config.Icon;

  return (
    <div
      role="alert"
      className={twMerge(
        clsx('flex items-start gap-3 rounded-xl border px-4 py-3 text-sm', config.container, className)
      )}
    >
      <Icon className="h-4 w-4 shrink-0 mt-0.5" />
      <div className="space-y-0.5">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="text-xs opacity-95">{children}</div>}
      </div>
    </div>
  );
}

export default Alert;
