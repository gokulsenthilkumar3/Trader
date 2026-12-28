"use client";

import React, { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { triggerServerExport } from "@/lib/export";
import { Download } from "lucide-react";

interface EChartBoxProps {
  title: string;
  subtitle?: string;
  option: echarts.EChartsCoreOption;
  height?: number;
  csvRows?: Record<string, string | number>[];
  fileBaseName?: string;
  headerActions?: React.ReactNode;
  onPointClick?: (params: unknown) => void;
}

export function EChartBox({
  title,
  subtitle,
  option,
  height = 290,
  csvRows,
  fileBaseName = "tradebridge-chart",
  headerActions,
  onPointClick,
}: EChartBoxProps) {
  const elRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!elRef.current) return;
    const chart = echarts.init(elRef.current);
    chartRef.current = chart;

    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    chart.setOption(option, true);
    chart.off("click");
    if (onPointClick) {
      chart.on("click", onPointClick);
    }
  }, [option, onPointClick]);

  const handleExportPng = () => {
    const chart = chartRef.current;
    if (!chart) return;
    const url = chart.getDataURL({ type: "png", backgroundColor: "#FFFFFF", pixelRatio: 2 });
    const a = document.createElement("a");
    a.href = url;
    a.download = `${fileBaseName}.png`;
    a.click();
  };

  const handleExportCsv = () => {
    if (!csvRows || csvRows.length === 0) return;
    const headers = Object.keys(csvRows[0]);
    const lines = [
      headers.join(","),
      ...csvRows.map((row) =>
        headers.map((h) => `"${String(row[h] ?? "").replace(/"/g, '""')}"`).join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${fileBaseName}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="rounded-[14px] border border-[var(--line)] bg-[var(--surface)] p-4 shadow-[var(--shadow)] transition-colors duration-200">
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-[15px] font-semibold text-[var(--ink)]">{title}</h3>
          {subtitle && <p className="text-[12px] text-[var(--muted)]">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {headerActions}
          <button
            type="button"
            onClick={handleExportPng}
            title="Export PNG"
            className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 px-2.5 py-1 text-[11px] font-medium text-[var(--ink)] transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
          >
            <Download className="h-3 w-3" />
            PNG
          </button>
          {csvRows && csvRows.length > 0 && (
            <>
              <button
                type="button"
                onClick={handleExportCsv}
                title="Export CSV"
                className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 px-2.5 py-1 text-[11px] font-medium text-[var(--ink)] transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
              >
                <Download className="h-3 w-3" />
                CSV
              </button>
              <button
                type="button"
                onClick={() =>
                  void triggerServerExport({
                    format: "xlsx",
                    title,
                    rows: csvRows,
                    filename: fileBaseName,
                  })
                }
                title="Export XLSX"
                className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 px-2.5 py-1 text-[11px] font-medium text-[var(--ink)] transition hover:border-[var(--brand)] hover:text-[var(--brand)]"
              >
                XLSX
              </button>
            </>
          )}
        </div>
      </div>
      <div
        ref={elRef}
        role="img"
        aria-label={`${title}${subtitle ? ` — ${subtitle}` : ""}`}
        style={{ height: `${height}px`, width: "100%" }}
      />
      {csvRows && csvRows.length > 0 && (
        <div className="sr-only">
          <table>
            <caption>{title}</caption>
            <tbody>
              {csvRows.slice(0, 15).map((row, idx) => (
                <tr key={idx}>
                  {Object.entries(row).map(([k, v]) => (
                    <td key={k}>{`${k}: ${String(v)}`}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
