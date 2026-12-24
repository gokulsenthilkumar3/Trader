export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export async function triggerServerExport(params: {
  format: "csv" | "xlsx" | "pdf" | "ics";
  title: string;
  subtitle?: string;
  summary_lines?: string[];
  rows: Record<string, unknown>[];
  filename?: string;
}) {
  const res = await fetch("/api/v1/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      format: params.format,
      title: params.title,
      subtitle: params.subtitle ?? "",
      summary_lines: params.summary_lines ?? [],
      rows: params.rows,
    }),
  });
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const base = params.filename || params.title.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  downloadBlob(blob, `${base}.${params.format}`);
}
