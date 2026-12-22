"use client";

import React, { useEffect, useState } from "react";

export type BadgeTone = "neutral" | "blue" | "positive" | "warning" | "risk";

export function Badge({
  tone = "neutral",
  children,
  title,
  className = "",
}: {
  tone?: BadgeTone;
  children: React.ReactNode;
  title?: string;
  className?: string;
}) {
  const styles: Record<BadgeTone, string> = {
    neutral: "bg-[var(--surface-2)] text-[var(--muted)] border-[var(--line)]",
    blue: "bg-[var(--brand-soft)] text-[var(--brand)] border-[var(--brand)]/25",
    positive: "bg-[#2F9E6E]/12 text-[#1E7550] border-[#2F9E6E]/30",
    warning: "bg-[#E8A33D]/15 text-[#B46E0F] border-[#E8A33D]/35",
    risk: "bg-[#D6564A]/12 text-[#B83B30] border-[#D6564A]/30",
  };

  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium leading-4 ${styles[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export const StatusBadge = Badge;

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = "",
  noPadding = false,
  flat = false,
}: {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  noPadding?: boolean;
  flat?: boolean;
}) {
  return (
    <section
      className={`${
        flat
          ? ""
          : "rounded-[14px] border border-[var(--line)] bg-[var(--surface)] shadow-[var(--shadow)]"
      } ${className}`}
    >
      {(title || actions) && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 ${
            flat ? "pb-3" : "border-b border-[var(--line)] px-5 py-3.5"
          }`}
        >
          <div>
            {title && (
              <h2 className="text-[17px] font-semibold leading-6 text-[var(--ink)]">{title}</h2>
            )}
            {subtitle && <p className="mt-0.5 text-[13px] text-[var(--muted)]">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={noPadding ? "" : flat ? "" : "p-5"}>{children}</div>
    </section>
  );
}

export function InputField({
  label,
  children,
  error,
}: {
  label: string;
  children: React.ReactNode;
  error?: string;
}) {
  return (
    <label className="flex flex-col gap-1.5 text-[12px]">
      <span className="font-medium text-[var(--muted)]">{label}</span>
      {children}
      {error && (
        <span role="alert" className="text-[11.5px] text-[#B83B30]">
          {error}
        </span>
      )}
    </label>
  );
}

export const inputClass = "field w-full";

export function useCountUp(target: number, durationMs = 750) {
  const [value, setValue] = useState(0);

  useEffect(() => {
    if (!Number.isFinite(target)) {
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(1, elapsed / durationMs);
      const eased = 1 - Math.pow(1 - progress, 3);
      setValue(target * eased);
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, durationMs]);

  return Number.isFinite(target) ? value : 0;
}
