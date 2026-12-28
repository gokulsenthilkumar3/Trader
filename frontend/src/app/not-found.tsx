import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col items-center justify-center gap-4 px-6 text-center">
      <div className="text-[13px] font-semibold uppercase tracking-wide text-[var(--brand)]">Error 404</div>
      <h1 className="text-3xl font-semibold">We couldn&apos;t find that page</h1>
      <p className="text-[var(--muted)]">
        The page may have moved, or the country, region or report you opened doesn&apos;t exist.
      </p>
      <Link href="/" className="rounded-full bg-[var(--brand)] px-5 py-2 text-sm font-medium text-white">
        Back to the trade desk
      </Link>
    </main>
  );
}
