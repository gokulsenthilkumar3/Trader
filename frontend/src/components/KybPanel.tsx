"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import { Badge, Button, EmptyState, InputField, Panel, inputClass, useToast } from "@/components/ui";
import { api } from "@/lib/api";

const STATUS_COPY: Record<string, { label: string; tone: "positive" | "blue" | "risk" | "neutral" }> = {
  pending_kyb: { label: "Not submitted", tone: "neutral" },
  kyb_submitted: { label: "With a reviewer", tone: "blue" },
  kyb_rejected: { label: "Needs changes", tone: "risk" },
  kyb_revoked: { label: "Withdrawn", tone: "risk" },
  verified_kyb: { label: "Verified", tone: "positive" },
};

export function KybPanel() {
  const { isAuthenticated, authUser } = useWorkspace();
  const qc = useQueryClient();
  const { toast } = useToast();
  const orgId = authUser?.org_id ?? "";
  const isAdmin = authUser?.role === "admin";
  const kyb = useQuery({ queryKey: ["kyb", orgId], queryFn: () => api.getKyb(orgId), enabled: isAuthenticated && Boolean(orgId) });
  const queue = useQuery({ queryKey: ["kyb-queue"], queryFn: () => api.kybQueue(), enabled: isAuthenticated && isAdmin });
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [decideErrors, setDecideErrors] = useState<Record<string, string>>({});
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["kyb"] });
    void qc.invalidateQueries({ queryKey: ["kyb-queue"] });
    void qc.invalidateQueries({ queryKey: ["account-status"] });
  };
  const fail = (title: string) => (e: Error) => toast({ title, description: e.message, tone: "error" });

  const upload = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.set("resource_type", "company");
      fd.set("resource_id", orgId);
      fd.set("doc_category", "kyb_registration");
      fd.set("file", file);
      return api.uploadDocument(fd);
    },
    onSuccess: refresh,
    onError: fail("Upload failed"),
  });
  const submit = useMutation({
    mutationFn: () => api.submitKyb(orgId),
    onSuccess: () => {
      toast({ title: "Sent for review", description: "A reviewer will check your documents.", tone: "success" });
      refresh();
    },
    onError: fail("Could not submit"),
  });
  const decide = useMutation({
    mutationFn: (v: { id: string; approve: boolean }) => api.decideKyb(v.id, v.approve, notes[v.id] ?? ""),
    onSuccess: (_r, v) => {
      setDecideErrors((m) => ({ ...m, [v.id]: "" }));
      refresh();
    },
    onError: (e: Error, v) => {
      setDecideErrors((m) => ({ ...m, [v.id]: e.message }));
      fail("Decision failed")(e);
    },
  });

  const openDoc = (id: string) =>
    void api
      .documentLink(id)
      .then((r) => window.open(`/api/v1${r.signed_download_path}`, "_blank", "noopener"))
      .catch(fail("Could not open document"));

  const s = kyb.data;
  const copy = s?.expired
    ? { label: "Expired: renew", tone: "risk" as const }
    : (STATUS_COPY[s?.status ?? "pending_kyb"] ?? STATUS_COPY.pending_kyb);
  const canEdit = s && (s.status === "pending_kyb" || s.status === "kyb_rejected" || s.status === "kyb_revoked" || s.expired);

  return (
    <Panel title="Business verification (KYB)" subtitle="Needed before you can post RFQs, quote, list products or place orders">
      {!isAuthenticated ? (
        <EmptyState title="Sign in to verify your business" description="Verification is attached to your organization." />
      ) : (
        <div className="space-y-4 text-[13px]">
          {s && (
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="font-medium text-[var(--ink)]">{s.company_name}</span>
                <Badge tone={copy.tone}>{copy.label}</Badge>
              </div>
              {s.valid_until && !s.expired && s.status === "verified_kyb" && (
                <p className="text-[12px] text-[var(--muted)]">Valid until {s.valid_until.slice(0, 10)}. Renew before then to keep trading.</p>
              )}
              {(s.status === "kyb_rejected" || s.status === "kyb_revoked") && s.last_decision && (
                <p className="rounded-lg border border-[#D6564A]/35 bg-[#D6564A]/10 px-3 py-2 text-[12px] text-[#B83B30]">
                  Reviewer note: {s.last_decision.note}
                </p>
              )}
              <ul className="text-[12px] text-[var(--muted)]">
                {s.documents.length === 0 ? <li>No documents uploaded yet.</li> : s.documents.map((d) => (
                  <li key={d.id}>
                    {d.filename} ({d.category.replace("kyb_", "")}){" "}
                    <button type="button" className="text-[var(--brand)] hover:underline" onClick={() => openDoc(d.id)}>View</button>
                  </li>
                ))}
              </ul>
              {canEdit && (
                <div className="flex flex-wrap items-center gap-2">
                  <label className="cursor-pointer rounded-lg border border-[var(--line)] px-3 py-1.5 text-[12px] hover:bg-[var(--surface-2)]">
                    Upload registration certificate (PDF/PNG/JPG)
                    <input
                      type="file"
                      accept=".pdf,.png,.jpg,.jpeg"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) upload.mutate(f);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  <Button size="sm" variant="primary" loading={submit.isPending} disabled={s.documents.length === 0} onClick={() => submit.mutate()}>
                    Submit for review
                  </Button>
                </div>
              )}
            </div>
          )}
          {isAdmin && (
            <div className="space-y-3 border-t border-[var(--line)] pt-3">
              <div className="font-semibold text-[var(--ink)]">Reviewer queue</div>
              {(queue.data ?? []).length === 0 && <p className="text-[12px] text-[var(--muted)]">Nothing waiting.</p>}
              {(queue.data ?? []).map((q) => (
                <div key={q.company_id} className="space-y-2 rounded-lg border border-[var(--line)] p-3">
                  <div className="font-medium">{q.company_name} <span className="text-[var(--muted)]">({q.country_iso2})</span></div>
                  <ul className="text-[12px] text-[var(--muted)]">
                    {q.documents.map((d) => (
                      <li key={d.id}>
                        {d.filename} · {d.category.replace("kyb_", "")} · sha256 {d.sha256.slice(0, 10)}…{" "}
                        <button type="button" className="text-[var(--brand)] hover:underline" onClick={() => openDoc(d.id)}>View</button>
                      </li>
                    ))}
                  </ul>
                  {q.screening_active === false && (
                    <div className="rounded-lg border border-[#B26B00]/40 bg-[#B26B00]/10 px-3 py-2 text-[12px] text-[#8A5400]">
                      Sanctions lists are not loaded, so no screening was done. Run the sanctions ingest or screen this company manually before approving.
                    </div>
                  )}
                  {(q.sanctions_hits ?? []).length > 0 && (
                    <div className="rounded-lg border border-[#D6564A]/35 bg-[#D6564A]/10 px-3 py-2 text-[12px] text-[#B83B30]">
                      <div className="font-semibold">Possible sanctions match: review before approving</div>
                      {q.sanctions_hits!.map((h) => (
                        <div key={h.listed_name + h.list}>
                          {h.listed_name} · {h.list} · {Math.round(h.score * 100)}% {h.exact ? "(exact)" : ""} {h.programs && `· ${h.programs}`}
                        </div>
                      ))}
                      <div className="mt-1 text-[11px]">If this is a different entity, say why in the note (10+ characters) to approve.</div>
                    </div>
                  )}
                  <InputField label="Decision note" error={decideErrors[q.company_id]}>
                    <input placeholder="Required to reject, or to approve over a possible match (10+ characters)" value={notes[q.company_id] ?? ""}
                      onChange={(e) => { setNotes({ ...notes, [q.company_id]: e.target.value }); setDecideErrors((m) => ({ ...m, [q.company_id]: "" })); }}
                      className={inputClass} />
                  </InputField>
                  <div className="flex gap-2">
                    <Button size="sm" variant="primary" onClick={() => decide.mutate({ id: q.company_id, approve: true })}>Approve</Button>
                    <Button size="sm" variant="secondary" onClick={() => decide.mutate({ id: q.company_id, approve: false })}>Reject</Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}
