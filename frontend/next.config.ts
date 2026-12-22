import type { NextConfig } from "next";

const backendOrigin = process.env.TRADEBRIDGE_BACKEND_URL || "http://127.0.0.1:8000";

const isDev = process.env.NODE_ENV !== "production";

// Everything the app loads is same-origin (the API is proxied through /api), so the policy can be tight. Next.js needs
// inline scripts for hydration; dev mode additionally needs eval for hot reload.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self'${isDev ? " ws: http://localhost:* http://127.0.0.1:*" : ""}`,
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendOrigin}/v1/:path*`,
      },
      {
        source: "/api/health",
        destination: `${backendOrigin}/health`,
      },
      {
        source: "/api/health/:path*",
        destination: `${backendOrigin}/health/:path*`,
      },
      {
        source: "/api/metrics",
        destination: `${backendOrigin}/metrics`,
      },
    ];
  },
};

export default nextConfig;
