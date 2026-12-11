import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

const VARIANT_STYLES = {
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  pass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  success: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  running: 'bg-blue-100 text-blue-800 border-blue-300',
  warning: 'bg-amber-50 text-amber-700 border-amber-200',
  medium: 'bg-amber-50 text-amber-700 border-amber-200',
  critical: 'bg-rose-50 text-rose-700 border-rose-200',
  failed: 'bg-rose-50 text-rose-700 border-rose-200',
  fail: 'bg-rose-50 text-rose-700 border-rose-200',
  high: 'bg-rose-50 text-rose-700 border-rose-200',
  low: 'bg-slate-100 text-[#475569] border-slate-200',
  info: 'bg-blue-100 text-blue-800 border-blue-200',
  pending: 'bg-slate-100 text-[#475569] border-slate-200',
  idle: 'bg-slate-100 text-[#475569] border-slate-200',
};

export function Badge({ variant = 'pending', className, children, ...props }) {
  const key = String(variant).toLowerCase();
  const style = VARIANT_STYLES[key] || VARIANT_STYLES.pending;

  return (
    <span
      className={twMerge(
        clsx(
          'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium tracking-wide',
          style,
          className
        )
      )}
      {...props}
    >
      {children}
    </span>
  );
}

export default Badge;
