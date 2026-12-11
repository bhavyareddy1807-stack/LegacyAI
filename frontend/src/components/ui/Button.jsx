import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

const BUTTON_VARIANTS = {
  primary: 'bg-[#2563EB] hover:bg-[#1D4ED8] text-white border-transparent shadow-sm',
  deep: 'bg-[#2563EB] hover:bg-[#1D4ED8] text-white border-transparent shadow-sm',
  secondary: 'bg-white hover:bg-blue-50 text-[#0F172A] border-[#DBEAFE]',
  ghost: 'bg-transparent hover:bg-blue-50 text-[#475569] hover:text-[#0F172A] border-transparent',
  danger: 'bg-rose-600 hover:bg-rose-700 text-white border-transparent',
};

export function Button({ variant = 'primary', className, children, disabled, ...props }) {
  return (
    <button
      disabled={disabled}
      className={twMerge(
        clsx(
          'inline-flex items-center justify-center gap-2 rounded-lg border px-4 py-2 text-sm font-semibold transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500/40 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer',
          BUTTON_VARIANTS[variant] || BUTTON_VARIANTS.primary,
          className
        )
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export default Button;
