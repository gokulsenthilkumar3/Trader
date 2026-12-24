"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import { Button, EmptyState, InputField, Panel, inputClass, useToast } from "@/components/ui";
import { api, fieldErrorsOf } from "@/lib/api";
import { EMAIL_RE, emailError } from "@/lib/formChecks";

export function TeamPanel() {
  const { isAuthenticated } = useWorkspace();
  const qc = useQueryClient();
  const { toast } = useToast();
  const [email, setEmail] = useState("");
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const team = useQuery({ queryKey: ["team"], queryFn: () => api.listTeam(), enabled: isAuthenticated });
  const invite = useMutation({
    mutationFn: () => api.inviteTeammate(email.trim()),
    onSuccess: (r) => {
      toast({
        title: r.email_sent ? "Invitation sent" : "Invitation created",
        description: r.email_sent ? `${r.invited} will get a link valid for 7 days.` : "Email delivery is not configured, so no email was sent.",
        tone: r.email_sent ? "success" : "info",
      });
      setEmail("");
      setServerErrors({});
    },
    onError: (e: Error) => {
      setServerErrors(fieldErrorsOf(e));
      toast({ title: "Could not invite", description: e.message, tone: "error" });
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.removeTeammate(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["team"] }),
    onError: (e: Error) => toast({ title: "Could not remove", description: e.message, tone: "error" }),
  });

  return (
    <Panel title="Team" subtitle="People in your organization. Only the owner can invite or remove.">
      {!isAuthenticated ? (
        <EmptyState title="Sign in to manage your team" description="Teammates share your company's listings, RFQs and orders." />
      ) : (
        <div className="space-y-4">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (EMAIL_RE.test(email.trim())) invite.mutate();
            }}
          >
            <div className="flex-1">
              <InputField label="Teammate email" error={emailError(email) || serverErrors.email}>
                <input type="email" placeholder="teammate@company.com" value={email}
                  onChange={(e) => { setEmail(e.target.value); setServerErrors({}); }} className={inputClass} />
              </InputField>
            </div>
            <Button type="submit" variant="primary" size="sm" loading={invite.isPending} disabled={!EMAIL_RE.test(email.trim())} className="self-end">
              Invite
            </Button>
          </form>
          <ul className="divide-y divide-[var(--line)] text-[13px]">
            {(team.data ?? []).map((m) => (
              <li key={m.id} className="flex items-center justify-between py-2">
                <span>
                  <span className="font-medium text-[var(--ink)]">{m.full_name}</span>{" "}
                  <span className="text-[var(--muted)]">{m.email}{m.is_active ? "" : " (removed)"}</span>
                </span>
                {m.is_active && (
                  <Button size="sm" variant="ghost" onClick={() => remove.mutate(m.id)}>
                    Remove
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Panel>
  );
}
