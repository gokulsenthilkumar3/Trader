export interface FormDialogField {
  name: string;
  label: string;
  kind: "number" | "text" | "textarea";
  defaultValue?: string;
  min?: number; // number: must be greater than this
  max?: number;
  minLength?: number; // text: minimum characters after trimming
  help?: string;
}

/** Per-field validation message, or "" when the value is acceptable. */
export function validateField(f: FormDialogField, raw: string): string {
  const v = raw.trim();
  if (f.kind === "number") {
    if (v === "" || Number.isNaN(Number(v))) return "Enter a number.";
    const n = Number(v);
    if (f.min !== undefined && n <= f.min) return `Must be greater than ${f.min}.`;
    if (f.max !== undefined && n > f.max) return `Must be at most ${f.max.toLocaleString()}.`;
    return "";
  }
  const need = f.minLength ?? 1;
  return v.length < need ? `Enter at least ${need} characters.` : "";
}
