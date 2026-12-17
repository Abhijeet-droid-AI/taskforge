import type { NextConfig } from "next";

// The browser calls /api/* on the frontend origin. Next.js forwards those
// requests to the FastAPI backend, so the HttpOnly auth cookie stays first-party.
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
