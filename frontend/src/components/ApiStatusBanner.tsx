"use client";

import { useEffect, useState } from "react";
import { API_FAILURE_EVENT, type ApiFailureDetail } from "@/lib/api";

/** Tells the user which data feeds are failing right now and clears itself when they recover. */
export function ApiStatusBanner() {
  const [failing, setFailing] = useState<Record<string, string>>({});

  useEffect(() => {
    const onEvent = (e: Event) => {
      const d = (e as CustomEvent<ApiFailureDetail>).detail;
      setFailing((prev) => {
        if (d.ok) {
          if (!(d.feature in prev)) return prev;
          const next = { ...prev };
          delete next[d.feature];
          return next;
        }
        return prev[d.feature] === d.reason ? prev : { ...prev, [d.feature]: d.reason };
      });
    };
    window.addEventListener(API_FAILURE_EVENT, onEvent);
    return () => window.removeEventListener(API_FAILURE_EVENT, onEvent);
  }, []);

  const entries = Object.entries(failing);
  if (entries.length === 0) return null;
  return (
    <div role="alert" className="mx-4 mt-4 rounded-[14px] border border-amber-300/70 bg-amber-50 p-3 text-[13px] text-amber-900 lg:mx-7">
      <strong>Some data is temporarily unavailable.</strong>{" "}
      {entries.map(([feature, reason]) => `${feature} (${reason === "unreachable" ? "server unreachable" : reason === "slow" ? "responding slowly" : `error ${reason}`})`).join(", ")}.
      What you see for these sections may be out of date. We&apos;ll retry automatically.
    </div>
  );
}
