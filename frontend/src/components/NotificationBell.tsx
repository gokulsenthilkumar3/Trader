"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { useWorkspace } from "@/components/Providers";
import { api } from "@/lib/api";

/** Unread count and a dropdown of recent notices for the signed-in organization. */
export function NotificationBell() {
  const { isAuthenticated } = useWorkspace();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const q = useQuery({ queryKey: ["notifications"], queryFn: api.listNotifications, enabled: isAuthenticated, refetchInterval: 60_000 });
  const readAll = useMutation({
    mutationFn: api.markNotificationsRead,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  if (!isAuthenticated) return null;
  const unread = q.data?.unread ?? 0;
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-lg border border-[var(--line)] bg-[var(--surface)] p-2 text-[var(--muted)] hover:text-[var(--ink)]"
      >
        <Bell className="h-4 w-4" />
        {unread > 0 && (
          <span className="absolute -right-1 -top-1 min-w-[16px] rounded-full bg-[#D6564A] px-1 text-center text-[10px] font-semibold leading-4 text-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-80 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2 shadow-lg">
          <div className="flex items-center justify-between px-2 py-1 text-[12px] font-semibold text-[var(--ink)]">
            Notifications
            {unread > 0 && (
              <button type="button" className="text-[11px] font-normal text-[var(--brand)] hover:underline" onClick={() => readAll.mutate()}>
                Mark all read
              </button>
            )}
          </div>
          <ul className="max-h-80 divide-y divide-[var(--line)] overflow-auto text-[12px]">
            {(q.data?.items ?? []).length === 0 && <li className="px-2 py-3 text-[var(--muted)]">Nothing yet.</li>}
            {(q.data?.items ?? []).map((n) => {
              const body = (
                <>
                  <div className={n.read ? "text-[var(--muted)]" : "font-medium text-[var(--ink)]"}>{n.title}</div>
                  {n.body && <div className="text-[11px] text-[var(--muted)]">{n.body}</div>}
                  <div className="text-[10.5px] text-[var(--muted)]">{new Date(n.created_at).toLocaleString()}</div>
                </>
              );
              return (
                <li key={n.id} className="px-2 py-2">
                  {n.link ? (
                    <Link href={n.link} onClick={() => setOpen(false)}>
                      {body}
                    </Link>
                  ) : (
                    body
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
