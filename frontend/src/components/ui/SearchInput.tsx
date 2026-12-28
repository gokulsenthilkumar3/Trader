"use client";

import React, { useEffect, useRef, useState } from "react";
import { Clock, Search, X } from "lucide-react";

export function SearchInput({
  value,
  onChange,
  placeholder = "Search…",
  storageKey = "tb_recent_searches",
  enableShortcut = true,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  storageKey?: string;
  enableShortcut?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [focused, setFocused] = useState(false);
  const [recents, setRecents] = useState<string[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const saved = localStorage.getItem(storageKey);
      return saved ? (JSON.parse(saved) as string[]) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    if (!enableShortcut) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enableShortcut]);

  const commitRecent = (term: string) => {
    const clean = term.trim();
    if (clean.length < 2) return;
    const next = [clean, ...recents.filter((r) => r !== clean)].slice(0, 5);
    setRecents(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
  };

  return (
    <div className="relative">
      <label className="search-wrap field flex items-center gap-2 !py-1.5 !px-3">
        <Search className="h-3.5 w-3.5 shrink-0 text-[var(--muted)]" />
        <input
          ref={inputRef}
          type="text"
          value={value}
          onFocus={() => setFocused(true)}
          onBlur={() => {
            commitRecent(value);
            setTimeout(() => setFocused(false), 160);
          }}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commitRecent(value);
          }}
          placeholder={placeholder}
          className="w-full bg-transparent text-[13px] text-[var(--ink)] outline-none placeholder:text-[var(--muted)]"
        />
        {value ? (
          <button
            type="button"
            onClick={() => onChange("")}
            aria-label="Clear search"
            className="rounded-full p-0.5 text-[var(--muted)] hover:text-[var(--ink)]"
          >
            <X className="h-3 w-3" />
          </button>
        ) : (
          <kbd className="rounded bg-[var(--surface-2)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--muted)]">
            ⌘K
          </kbd>
        )}
      </label>

      {focused && recents.length > 0 && !value && (
        <div className="popover-enter absolute left-0 top-full z-40 mt-1.5 w-64 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2 shadow-xl">
          <div className="px-2 py-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--muted)]">
            Recent searches
          </div>
          {recents.map((item) => (
            <button
              key={item}
              type="button"
              onMouseDown={() => onChange(item)}
              className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12px] text-[var(--ink)] hover:bg-[var(--surface-2)]"
            >
              <Clock className="h-3 w-3 text-[var(--muted)]" />
              <span className="truncate">{item}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
