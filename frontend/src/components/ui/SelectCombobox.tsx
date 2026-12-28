"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Check, ChevronDown, Search } from "lucide-react";

export interface SelectOption {
  value: string;
  label: string;
  group?: string;
  sublabel?: string;
  prefix?: string;
}

type FlatRow =
  | { kind: "group"; group: string }
  | { kind: "option"; option: SelectOption; optionIdx: number };

export function SelectCombobox({
  options,
  value,
  onChange,
  placeholder = "Search…",
  selectedPrefix,
  icon,
  ariaLabel,
  loading = false,
  variant = "field",
  searchable = true,
  className = "",
  popoverWidthClass = "w-[320px]",
}: {
  options: SelectOption[];
  value: string;
  onChange: (val: string) => void;
  placeholder?: string;
  selectedPrefix?: string;
  icon?: React.ReactNode;
  ariaLabel?: string;
  loading?: boolean;
  variant?: "field" | "pill";
  searchable?: boolean;
  className?: string;
  popoverWidthClass?: string;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [highlightedIdx, setHighlightedIdx] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const selectedOption = useMemo(
    () => options.find((o) => o.value === value),
    [options, value]
  );

  const { flatRows, flatOptions } = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? options.filter(
          (o) =>
            o.label.toLowerCase().includes(q) ||
            o.value.toLowerCase().includes(q) ||
            (o.group && o.group.toLowerCase().includes(q)) ||
            (o.sublabel && o.sublabel.toLowerCase().includes(q))
        )
      : options;

    const hasGroups = filtered.some((o) => Boolean(o.group));
    const rows: FlatRow[] = [];
    const optsOnly: SelectOption[] = [];

    if (!hasGroups) {
      filtered.forEach((opt, idx) => {
        rows.push({ kind: "option", option: opt, optionIdx: idx });
        optsOnly.push(opt);
      });
      return { flatRows: rows, flatOptions: optsOnly };
    }

    const grouped = new Map<string, SelectOption[]>();
    for (const opt of filtered) {
      const grp = opt.group || "Other";
      const arr = grouped.get(grp) ?? [];
      arr.push(opt);
      grouped.set(grp, arr);
    }
    let idx = 0;
    for (const [grp, items] of grouped.entries()) {
      rows.push({ kind: "group", group: grp });
      for (const item of items) {
        rows.push({ kind: "option", option: item, optionIdx: idx });
        optsOnly.push(item);
        idx += 1;
      }
    }
    return { flatRows: rows, flatOptions: optsOnly };
  }, [options, query]);

  const rowVirtualizer = useVirtualizer({
    count: flatRows.length,
    getScrollElement: () => listRef.current,
    estimateSize: (index) => (flatRows[index]?.kind === "group" ? 26 : 38),
    overscan: 10,
  });

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (!open) {
      if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        setOpen(true);
      }
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlightedIdx((prev) => Math.min(Math.max(0, flatOptions.length - 1), prev + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlightedIdx((prev) => Math.max(0, prev - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = flatOptions[highlightedIdx];
      if (target) {
        onChange(target.value);
        setOpen(false);
        setQuery("");
      }
    }
  };

  const triggerClass =
    variant === "pill"
      ? `inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--ink)] shadow-[0_1px_2px_rgba(31,41,51,0.03)] transition duration-150 hover:border-[var(--brand)]/50 ${className}`
      : `field flex w-full items-center justify-between gap-2 text-left text-[13px] ${className}`;

  return (
    <div ref={containerRef} className="relative" onKeyDown={handleKeyDown}>
      <button
        type="button"
        role="combobox"
        aria-label={ariaLabel}
        aria-expanded={open}
        aria-controls="select-combobox-list"
        onClick={() => {
          setOpen((v) => !v);
          setHighlightedIdx(0);
        }}
        className={triggerClass}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          {icon}
          <span className="truncate">
            {loading
              ? "Loading…"
              : selectedOption
              ? `${selectedPrefix ?? ""}${selectedOption.prefix ? `${selectedOption.prefix} ` : ""}${selectedOption.label}`
              : value || placeholder}
          </span>
        </span>
        <ChevronDown className={`h-3.5 w-3.5 shrink-0 text-[var(--muted)] transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div
          className={`popover-enter absolute left-0 top-full z-50 mt-1.5 min-w-full ${popoverWidthClass} rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-2 shadow-2xl`}
        >
          {(searchable || options.length > 8) && (
            <div className="mb-2 flex items-center gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/65 px-2.5 py-1.5">
              <Search className="h-3.5 w-3.5 shrink-0 text-[var(--muted)]" />
              <input
                autoFocus
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setHighlightedIdx(0);
                }}
                placeholder={placeholder}
                className="w-full bg-transparent text-[12.5px] text-[var(--ink)] placeholder:text-[var(--muted)] focus:outline-none"
              />
              <span className="num text-[11px] text-[var(--muted)]">{flatOptions.length}</span>
            </div>
          )}

          <div ref={listRef} id="select-combobox-list" role="listbox" className="max-h-[290px] overflow-auto">
            {flatRows.length === 0 ? (
              <div className="py-5 text-center text-[12px] text-[var(--muted)]">No matches found.</div>
            ) : (
              <div
                style={{
                  height: `${rowVirtualizer.getTotalSize()}px`,
                  width: "100%",
                  position: "relative",
                }}
              >
                {rowVirtualizer.getVirtualItems().map((vRow) => {
                  const row = flatRows[vRow.index];
                  if (!row) return null;
                  if (row.kind === "group") {
                    return (
                      <div
                        key={`grp-${row.group}-${vRow.index}`}
                        style={{
                          position: "absolute",
                          top: 0,
                          left: 0,
                          width: "100%",
                          height: `${vRow.size}px`,
                          transform: `translateY(${vRow.start}px)`,
                        }}
                        className="truncate px-2.5 py-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--brand)]"
                      >
                        {row.group}
                      </div>
                    );
                  }
                  const opt = row.option;
                  const active = opt.value === value;
                  const highlighted = row.optionIdx === highlightedIdx;
                  return (
                    <button
                      key={`opt-${opt.value}-${vRow.index}`}
                      type="button"
                      role="option"
                      aria-selected={active}
                      style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        width: "100%",
                        height: `${vRow.size}px`,
                        transform: `translateY(${vRow.start}px)`,
                      }}
                      onMouseEnter={() => setHighlightedIdx(row.optionIdx)}
                      onClick={() => {
                        onChange(opt.value);
                        setOpen(false);
                        setQuery("");
                      }}
                      className={`flex items-center justify-between gap-2 rounded-lg px-2.5 text-left text-[12.5px] transition ${
                        active
                          ? "bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                          : highlighted
                          ? "bg-[var(--surface-2)] text-[var(--ink)]"
                          : "text-[var(--ink)]"
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-1.5 truncate">
                        {opt.prefix && <span>{opt.prefix}</span>}
                        <span className="truncate">{opt.label}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-1.5">
                        {opt.sublabel && <span className="num text-[11px] text-[var(--muted)]">{opt.sublabel}</span>}
                        {active && <Check className="h-3.5 w-3.5 text-[var(--brand)]" />}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
