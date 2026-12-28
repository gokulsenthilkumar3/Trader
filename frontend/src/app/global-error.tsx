"use client";

export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", textAlign: "center", padding: "20vh 1.5rem" }}>
        <h1>TradeBridge is temporarily unavailable</h1>
        <p>We hit a critical error loading the app. Please try again in a moment.</p>
        <button onClick={reset} style={{ padding: "0.5rem 1.25rem", borderRadius: 999 }}>
          Reload
        </button>
      </body>
    </html>
  );
}
