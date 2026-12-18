"use client";

import React, { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "positive";

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: "sm" | "md";
  loading?: boolean;
}

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  className = "",
  children,
  disabled,
  ...props
}: ButtonProps) {
  const variantClass =
    variant === "primary" || variant === "positive"
      ? "btn"
      : variant === "ghost"
      ? "btn btn-ghost"
      : "btn btn-secondary";

  const sizeClass = size === "sm" ? "!px-3.5 !py-1.5 !text-[12px]" : "";

  return (
    <button
      disabled={disabled || loading}
      className={`${variantClass} ${sizeClass} focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0F766E] ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {children}
    </button>
  );
}

type BadgeTone = "neutral" | "blue" | "positive" | "warning" | "risk";

export function StatusBadge({
  tone = "neutral",
  children,
  title,
}: {
  tone?: BadgeTone;
  children: React.ReactNode;
  title?: string;
}) {
  const styles: Record<BadgeTone, string> = {
    neutral: "bg-[#F3EEE6] text-[#6B7280] border-[#E8E1D6]",
    blue: "bg-[#D9F0EC] text-[#0F766E] border-[#0F766E]/20",
    positive: "bg-[#2F9E6E]/12 text-[#1E7550] border-[#2F9E6E]/25",
    warning: "bg-[#E8A33D]/15 text-[#9A6312] border-[#E8A33D]/35",
    risk: "bg-[#D6564A]/12 text-[#A8382E] border-[#D6564A]/30",
  };

  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium leading-4 ${styles[tone]}`}
    >
      {children}
    </span>
  );
}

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
          : "rounded-[14px] border border-[#E8E1D6] bg-white shadow-[0_1px_2px_rgba(31,41,51,0.04),0_8px_24px_rgba(31,41,51,0.06)]"
      } ${className}`}
    >
      {(title || actions) && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 ${
            flat ? "pb-3" : "border-b border-[#E8E1D6] px-5 py-3.5"
          }`}
        >
          <div>
            {title && (
              <h2 className="text-[17px] font-semibold leading-6 text-[#1F2933]">{title}</h2>
            )}
            {subtitle && <p className="mt-0.5 text-[13px] text-[#6B7280]">{subtitle}</p>}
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
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1.5 text-[12px]">
      <span className="font-medium text-[#6B7280]">{label}</span>
      {children}
    </label>
  );
}

export const inputClass = "field w-full";

export function useCountUp(target: number, durationMs = 800) {
  const [value, setValue] = useState(0);

  useEffect(() => {
    if (!Number.isFinite(target)) {
      setValue(0);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(1, elapsed / durationMs);
      // easeOutCubic
      const eased = 1 - Math.pow(1 - progress, 3);
      setValue(target * eased);
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, durationMs]);

  return value;
}

export function SkeletonRows({ rows = 5 }: { rows?: number }) {
  return (
    <div className="space-y-2.5 py-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="flex h-14 items-center justify-between gap-4 rounded-[12px] border border-[#E8E1D6] bg-white px-4"
        >
          <div className="skeleton h-4 w-36" />
          <div className="skeleton h-4 w-20" />
          <div className="skeleton h-4 w-16" />
          <div className="skeleton h-4 w-20" />
          <div className="skeleton h-4 w-24" />
          <div className="skeleton h-7 w-20 !rounded-full" />
        </div>
      ))}
    </div>
  );
}
