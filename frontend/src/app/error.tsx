"use client";

import { useEffect } from "react";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col items-center justify-center gap-4 px-6 text-center">
      <div className="text-[13px] font-semibold uppercase tracking-wide text-[var(--brand)]">Something went wrong</div>
      <h1 className="text-3xl font-semibold">This view failed to load</h1>
      <p className="text-[var(--muted)]">
        An unexpected error occurred. Your data is safe. Try again, and if it keeps happening, contact support
        {error.digest ? ` with reference ${error.digest}` : ""}.
      </p>
      <button onClick={reset} className="rounded-full bg-[var(--brand)] px-5 py-2 text-sm font-medium text-white">
        Try again
      </button>
    </main>
  );
}
