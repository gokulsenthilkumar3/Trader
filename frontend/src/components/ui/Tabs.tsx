"use client";

import React, { useEffect, useRef, useState } from "react";

export interface TabOption {
  id: string;
  label: string;
  count?: number;
}

export function Tabs({
  tabs,
  value,
  onChange,
  className = "",
}: {
  tabs: TabOption[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const btnRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const [indicator, setIndicator] = useState<{ left: number; width: number }>({ left: 0, width: 0 });

  useEffect(() => {
    const activeEl = btnRefs.current.get(value);
    const parentEl = containerRef.current;
    if (activeEl && parentEl) {
      const aRect = activeEl.getBoundingClientRect();
      const pRect = parentEl.getBoundingClientRect();
      setIndicator({
        left: aRect.left - pRect.left,
        width: aRect.width,
      });
    }
  }, [value, tabs]);

  return (
    <div
      ref={containerRef}
      role="tablist"
      className={`relative flex flex-wrap items-center gap-1 border-b border-[var(--line)] ${className}`}
    >
      {tabs.map((t) => {
        const active = t.id === value;
        return (
          <button
            key={t.id}
            ref={(el) => {
              if (el) btnRefs.current.set(t.id, el);
            }}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(t.id)}
            className={`relative px-3.5 py-2.5 text-[13px] font-medium transition-colors duration-200 ${
              active ? "font-semibold text-[var(--brand)]" : "text-[var(--muted)] hover:text-[var(--ink)]"
            }`}
          >
            <span>{t.label}</span>
            {typeof t.count === "number" && (
              <span className="num ml-1.5 rounded-full bg-[var(--surface-2)] px-1.5 py-0.5 text-[11px] text-[var(--muted)]">
                {t.count}
              </span>
            )}
          </button>
        );
      })}
      <span
        aria-hidden="true"
        className="pointer-events-none absolute bottom-0 h-[2.5px] rounded-full bg-[var(--brand)] transition-all duration-300 ease-out"
        style={{
          transform: `translateX(${indicator.left}px)`,
          width: `${indicator.width}px`,
        }}
      />
    </div>
  );
}
