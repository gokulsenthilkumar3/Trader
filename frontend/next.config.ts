import type { NextConfig } from "next";

const backendOrigin = process.env.TRADEBRIDGE_BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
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
