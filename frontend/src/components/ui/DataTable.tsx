"use client";

import React, { useMemo, useState } from "react";
import { triggerServerExport } from "@/lib/export";
import {
  ArrowUpDown,
  Check,
  ChevronLeft,
  ChevronRight,
  Columns3,
  Copy,
  Download,
  Rows3,
  Search,
} from "lucide-react";

export interface DataColumn<T> {
  key: string;
  header: React.ReactNode;
  align?: "left" | "right";
  sortable?: boolean;
  hideable?: boolean;
  render: (row: T) => React.ReactNode;
  exportValue?: (row: T) => string | number;
}

export function DataTable<T>({
  data,
  columns,
  rowKey,
  sortBy,
  sortDir,
  onSort,
  page = 1,
  totalPages = 1,
  totalCount,
  onPageChange,
  exportTitle,
  defaultHiddenKeys = [],
  searchable = true,
  searchPlaceholder = "Filter visible rows…",
}: {
  data: T[];
  columns: DataColumn<T>[];
  rowKey: (row: T) => string;
  sortBy?: string;
  sortDir?: "asc" | "desc";
  onSort?: (key: string) => void;
  page?: number;
  totalPages?: number;
  totalCount?: number;
  onPageChange?: (page: number) => void;
  exportTitle?: string;
  defaultHiddenKeys?: string[];
  searchable?: boolean;
  searchPlaceholder?: string;
}) {
  const [hiddenCols, setHiddenCols] = useState<Set<string>>(() => new Set(defaultHiddenKeys));
  const [colMenuOpen, setColMenuOpen] = useState(false);
  const [compact, setCompact] = useState(false);
  const [exportingFmt, setExportingFmt] = useState<string | null>(null);
  const [tableSearch, setTableSearch] = useState("");
  const [copiedTable, setCopiedTable] = useState(false);

  const visibleColumns = useMemo(
    () => columns.filter((c) => !hiddenCols.has(c.key)),
    [columns, hiddenCols]
  );

  const filteredData = useMemo(() => {
    const q = tableSearch.trim().toLowerCase();
    if (!q) return data;
    return data.filter((row) =>
      columns.some((c) => {
        if (!c.exportValue) return false;
        return String(c.exportValue(row)).toLowerCase().includes(q);
      })
    );
  }, [data, columns, tableSearch]);

  const toggleColumn = (key: string) => {
    setHiddenCols((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const handleCopyTable = async () => {
    const headers = visibleColumns.map((c) =>
      typeof c.header === "string" ? c.header : c.key
    );
    const lines = [
      headers.join("\t"),
      ...filteredData.map((row) =>
        visibleColumns
          .map((c) =>
            c.exportValue
              ? String(c.exportValue(row)).replace(/[\t\r\n]+/g, " ")
              : ""
          )
          .join("\t")
      ),
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      setCopiedTable(true);
      setTimeout(() => setCopiedTable(false), 2000);
    } catch {
      // Fallback ignored if clipboard permissions restricted
    }
  };

  const handleExport = async (format: "csv" | "xlsx" | "pdf") => {
    if (!exportTitle) return;
    setExportingFmt(format);
    try {
      const exportRows = filteredData.map((row) => {
        const obj: Record<string, unknown> = {};
        for (const c of visibleColumns) {
          if (c.exportValue) {
            obj[c.key] = c.exportValue(row);
          }
        }
        return obj;
      });
      await triggerServerExport({
        format,
        title: exportTitle,
        subtitle: `Exported ${filteredData.length} records from TradeBridge`,
        rows: exportRows,
      });
    } finally {
      setExportingFmt(null);
    }
  };

  const safeTotalPages = Math.max(1, totalPages);
  const pageButtons = useMemo(() => {
    return Array.from({ length: Math.min(safeTotalPages, 9) }, (_, i) => i + 1);
  }, [safeTotalPages]);

  return (
    <div className="space-y-3">
      {/* Table Utility Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <button
              type="button"
              onClick={() => setColMenuOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[11.5px] font-medium text-[var(--ink)] hover:border-[var(--brand)]"
            >
              <Columns3 className="h-3.5 w-3.5 text-[var(--brand)]" />
              Columns ({visibleColumns.length}/{columns.length})
            </button>
            {colMenuOpen && (
              <div className="popover-enter absolute left-0 top-full z-40 mt-1.5 w-56 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2.5 shadow-xl">
                <div className="mb-1.5 text-[11px] font-semibold text-[var(--muted)]">Show / hide columns</div>
                <div className="space-y-1">
                  {columns
                    .filter((c) => c.hideable !== false)
                    .map((c) => (
                      <label
                        key={c.key}
                        className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-[12px] text-[var(--ink)] hover:bg-[var(--surface-2)]"
                      >
                        <input
                          type="checkbox"
                          checked={!hiddenCols.has(c.key)}
                          onChange={() => toggleColumn(c.key)}
                          className="accent-[var(--brand)]"
                        />
                        <span className="truncate">{typeof c.header === "string" ? c.header : c.key}</span>
                      </label>
                    ))}
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => setCompact((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[11.5px] font-medium text-[var(--ink)] hover:border-[var(--brand)]"
          >
            <Rows3 className="h-3.5 w-3.5 text-[var(--brand)]" />
            {compact ? "Dense rows" : "Comfortable"}
          </button>

          {searchable && data.length > 0 && columns.some((c) => Boolean(c.exportValue)) && (
            <label className="relative inline-flex items-center">
              <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[var(--muted)]" />
              <input
                type="search"
                value={tableSearch}
                onChange={(e) => setTableSearch(e.target.value)}
                placeholder={searchPlaceholder}
                aria-label="Filter table rows"
                className="field !rounded-full !py-1 !pl-8 !pr-3 text-[11.5px] w-44 sm:w-52"
              />
            </label>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {filteredData.length > 0 && columns.some((c) => Boolean(c.exportValue)) && (
            <button
              type="button"
              onClick={() => void handleCopyTable()}
              title="Copy visible rows to clipboard (spreadsheet-ready)"
              className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/60 px-2.5 py-1 text-[11px] font-semibold text-[var(--ink)] transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
            >
              {copiedTable ? <Check className="h-3 w-3 text-[var(--good)]" /> : <Copy className="h-3 w-3" />}
              {copiedTable ? "Copied" : "Copy table"}
            </button>
          )}
          {exportTitle && (
            <>
              {(["csv", "xlsx", "pdf"] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  disabled={Boolean(exportingFmt)}
                  onClick={() => void handleExport(fmt)}
                  className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/60 px-2.5 py-1 text-[11px] font-semibold uppercase text-[var(--ink)] transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
                >
                  <Download className="h-3 w-3" />
                  {exportingFmt === fmt ? "…" : fmt}
                </button>
              ))}
            </>
          )}
        </div>
      </div>

      {/* Responsive Table */}
      <div className="overflow-x-auto">
        <table className={`tb-table ${compact ? "tb-compact" : ""}`}>
          <thead>
            <tr className="text-left">
              {visibleColumns.map((col) => (
                <th
                  key={col.key}
                  className={col.align === "right" ? "text-right" : "text-left"}
                >
                  {col.sortable && onSort ? (
                    <button
                      type="button"
                      onClick={() => onSort(col.key)}
                      className={`inline-flex items-center gap-1 hover:text-[var(--ink)] ${
                        sortBy === col.key ? "font-bold text-[var(--brand)]" : ""
                      }`}
                    >
                      {col.header}
                      <ArrowUpDown className="h-3 w-3" />
                      {sortBy === col.key && (
                        <span className="text-[10px]">{sortDir === "asc" ? "↑" : "↓"}</span>
                      )}
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {filteredData.length === 0 ? (
              <tr>
                <td colSpan={visibleColumns.length} className="text-center text-[13px] text-[var(--muted)]">
                  No rows match “{tableSearch}”.
                </td>
              </tr>
            ) : (
              filteredData.map((row) => (
                <tr key={rowKey(row)} className="rise-row">
                  {visibleColumns.map((col) => (
                    <td key={col.key} className={col.align === "right" ? "text-right" : ""}>
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer with Sliding Pill Indicator */}
      {onPageChange && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--line)] pt-3.5">
          <div className="num text-[12.5px] text-[var(--muted)]">
            Page {page} of {safeTotalPages} ({totalCount ?? data.length} records)
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => onPageChange(Math.max(1, page - 1))}
              aria-label="Previous page"
              className="page-btn disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            {pageButtons.map((pNum) => (
              <button
                key={pNum}
                type="button"
                aria-current={pNum === page ? "page" : undefined}
                onClick={() => onPageChange(pNum)}
                className="page-btn num"
              >
                {pNum}
              </button>
            ))}
            <button
              type="button"
              disabled={page >= safeTotalPages}
              onClick={() => onPageChange(Math.min(safeTotalPages, page + 1))}
              aria-label="Next page"
              className="page-btn disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
