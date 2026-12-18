"use client";

import React from "react";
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
  const base =
    "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition duration-150 active:scale-[0.99] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#37688A] disabled:pointer-events-none disabled:opacity-50 motion-reduce:transition-none motion-reduce:active:scale-100 whitespace-nowrap";

  const sizes = {
    sm: "h-8 px-2.5 text-xs",
    md: "h-9 px-3.5 text-[13px]",
  }[size];

  const variants: Record<ButtonVariant, string> = {
    primary: "bg-[#37688A] text-white hover:bg-[#2C5470] border border-[#37688A]",
    positive: "bg-[#438675] text-white hover:bg-[#366E60] border border-[#438675]",
    secondary:
      "bg-white text-[#263746] border border-[#E1E6E8] hover:bg-[#F9FAFA] hover:border-[#CBD5DC]",
    ghost: "bg-transparent text-[#687887] border border-transparent hover:bg-[#ECEFEF] hover:text-[#263746]",
  };

  return (
    <button
      disabled={disabled || loading}
      className={`${base} ${sizes} ${variants[variant]} ${className}`}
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
    neutral: "bg-[#F4F5F3] text-[#687887] border-[#E1E6E8]",
    blue: "bg-[#37688A]/10 text-[#37688A] border-[#37688A]/20",
    positive: "bg-[#438675]/10 text-[#356C5E] border-[#438675]/25",
    warning: "bg-[#C18A45]/12 text-[#94662B] border-[#C18A45]/30",
    risk: "bg-[#B75F5B]/12 text-[#964643] border-[#B75F5B]/30",
  };

  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium leading-4 ${styles[tone]}`}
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
}: {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  noPadding?: boolean;
}) {
  return (
    <section
      className={`rounded-lg border border-[#E1E6E8] bg-white shadow-[0_1px_2px_rgba(38,55,70,0.03)] ${className}`}
    >
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E1E6E8] px-4 py-3">
          <div>
            {title && (
              <h2 className="text-[14px] font-semibold leading-5 text-[#263746]">{title}</h2>
            )}
            {subtitle && <p className="mt-0.5 text-[12px] text-[#687887]">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={noPadding ? "" : "p-4"}>{children}</div>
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
    <label className="flex flex-col gap-1 text-[12px]">
      <span className="font-medium text-[#687887]">{label}</span>
      {children}
    </label>
  );
}

export const inputClass =
  "h-9 w-full rounded-lg border border-[#E1E6E8] bg-white px-2.5 text-[13px] text-[#263746] transition duration-150 focus:border-[#37688A] focus:outline-none focus:ring-2 focus:ring-[#37688A]/15";
