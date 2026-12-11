import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function Card({ title, subtitle, action, className, children, ...props }) {
  return (
    <section
      className={twMerge(
        clsx(
          'rounded-xl border border-[#DBEAFE] bg-white shadow-sm shadow-blue-900/5',
          className
        )
      )}
      {...props}
    >
      {(title || action) && (
        <header className="flex items-center justify-between border-b border-[#DBEAFE] bg-[#F0F6FF]/60 px-5 py-3.5 rounded-t-xl">
          <div>
            {title && <h2 className="text-sm font-semibold text-[#0F172A]">{title}</h2>}
            {subtitle && <p className="text-xs text-[#475569] mt-0.5">{subtitle}</p>}
          </div>
          {action && <div>{action}</div>}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export default Card;
