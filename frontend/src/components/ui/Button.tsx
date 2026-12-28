"use client";

import React, { useRef } from "react";
import { Loader2 } from "lucide-react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "positive";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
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
  onClick,
  ...props
}: ButtonProps) {
  const btnRef = useRef<HTMLButtonElement>(null);

  const variantClass =
    variant === "primary" || variant === "positive"
      ? "btn"
      : variant === "danger"
      ? "btn btn-danger"
      : variant === "ghost"
      ? "btn btn-ghost"
      : "btn btn-secondary";

  const sizeClass = size === "sm" ? "!px-3.5 !py-1.5 !text-[12px]" : "";

  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    const el = btnRef.current;
    if (el && !disabled && !loading) {
      const rect = el.getBoundingClientRect();
      const sizePx = Math.max(rect.width, rect.height);
      const ripple = document.createElement("span");
      ripple.className = "btn-ripple";
      ripple.style.width = `${sizePx}px`;
      ripple.style.height = `${sizePx}px`;
      ripple.style.left = `${e.clientX - rect.left - sizePx / 2}px`;
      ripple.style.top = `${e.clientY - rect.top - sizePx / 2}px`;
      el.appendChild(ripple);
      setTimeout(() => ripple.remove(), 580);
    }
    onClick?.(e);
  };

  return (
    <button
      ref={btnRef}
      type={props.type ?? "button"}
      disabled={disabled || loading}
      onClick={handleClick}
      className={`${variantClass} ${sizeClass} focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--brand)] ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {children}
    </button>
  );
}
