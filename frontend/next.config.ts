import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Local development: browser calls FastAPI directly via NEXT_PUBLIC_API_BASE_URL.
  reactStrictMode: true,
};

export default nextConfig;
