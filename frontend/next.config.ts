import type { NextConfig } from "next";

// Browser: http://127.0.0.1:3000/api/v1/... (same origin; no CORS needed).
// Next server: forwards the request to FastAPI over Docker's private network.
// In local `npm run dev` outside Docker, fallback to FastAPI on localhost:8000.
const apiUpstream = (process.env.BACKEND_INTERNAL_URL ?? "http://127.0.0.1:8000")
  .replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // OpenAI/BGE learning generation may take over 30 seconds. The default
  // external-rewrite proxy timeout can reset the connection prematurely.
  // This is only for the self-hosted Docker development deployment.
  experimental: {
    proxyTimeout: 180_000, // 3 minutes; milliseconds
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${apiUpstream}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
