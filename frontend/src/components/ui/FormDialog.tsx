"use client";

import React, { useState } from "react";
import { Button } from "./Button";
import { Modal } from "./Overlays";
import { InputField, inputClass } from "./Primitives";
import { validateField } from "@/lib/formValidation";
import type { FormDialogField } from "@/lib/formValidation";

export { validateField };
export type { FormDialogField };

interface FormDialogProps {
  open: boolean;
  title: string;
  subtitle?: string;
  fields: FormDialogField[];
  submitLabel: string;
  busy?: boolean;
  onSubmit: (values: Record<string, string>) => void;
  onClose: () => void;
}

/** Mounted fresh each time the modal opens, so its state starts from the field defaults without an effect. */
function DialogForm({ fields, submitLabel, busy, onSubmit, onClose }: Pick<FormDialogProps, "fields" | "submitLabel" | "busy" | "onSubmit" | "onClose">) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(fields.map((f) => [f.name, f.defaultValue ?? ""])));
  const [errors, setErrors] = useState<Record<string, string>>({});

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const next = Object.fromEntries(fields.map((f) => [f.name, validateField(f, values[f.name] ?? "")]).filter(([, m]) => m));
    setErrors(next);
    if (Object.keys(next).length === 0) onSubmit(Object.fromEntries(fields.map((f) => [f.name, (values[f.name] ?? "").trim()])));
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {fields.map((f, i) => (
        <InputField key={f.name} label={f.label} error={errors[f.name]}>
          {f.kind === "textarea" ? (
            <textarea
              className={`${inputClass} min-h-[88px]`}
              value={values[f.name] ?? ""}
              autoFocus={i === 0}
              onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
            />
          ) : (
            <input
              className={inputClass}
              type={f.kind === "number" ? "number" : "text"}
              step={f.kind === "number" ? "any" : undefined}
              value={values[f.name] ?? ""}
              autoFocus={i === 0}
              onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
            />
          )}
          {f.help && <span className="text-[11.5px] text-[var(--muted)]">{f.help}</span>}
        </InputField>
      ))}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={busy}>
          {busy ? "Saving..." : submitLabel}
        </Button>
      </div>
    </form>
  );
}

export function FormDialog({ open, title, subtitle, fields, submitLabel, busy, onSubmit, onClose }: FormDialogProps) {
  return (
    <Modal open={open} onClose={onClose} title={title} subtitle={subtitle}>
      <DialogForm fields={fields} submitLabel={submitLabel} busy={busy} onSubmit={onSubmit} onClose={onClose} />
    </Modal>
  );
}
