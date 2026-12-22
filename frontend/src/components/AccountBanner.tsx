"use client";

import { useQuery } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import { api } from "@/lib/api";

/** Onboarding nudge: explains what is locked until the organization passes verification. */
export function AccountBanner() {
  const { isAuthenticated, authUser } = useWorkspace();
  const q = useQuery({
    queryKey: ["account-status", authUser?.id],
    queryFn: api.getAccount,
    enabled: Boolean(authUser) && isAuthenticated,
    staleTime: 60_000,
  });
  const a = q.data;
  if (!a || (a.can_transact && a.email_verified)) return null;
  return (
    <div role="status" className="mx-4 mt-4 rounded-[14px] border border-sky-300/70 bg-sky-50 p-3 text-[13px] text-sky-900 lg:mx-7">
      <strong>Finish setting up {a.company_name ?? "your organization"}.</strong>{" "}
      {!a.email_verified && <>Confirm your email using the link we sent to {a.email}. </>}
      {!a.can_transact && (
        <>
          Business verification is <em>{(a.verification_status ?? "pending").replace(/_/g, " ")}</em>: you can explore markets, tariffs and
          landed cost now, but publishing RFQs, quotations, listings and purchase orders unlocks once a reviewer approves your company.
        </>
      )}
    </div>
  );
}
