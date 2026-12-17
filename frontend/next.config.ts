import type { NextConfig } from "next";

// The browser calls /api/* on the frontend origin. Next.js forwards those
// requests to the FastAPI backend, so the HttpOnly auth cookie stays first-party.
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // Self-contained server bundle for the Docker image (copied by the Dockerfile).
  output: "standalone",
  // Allow the dev server (HMR and /_next assets) to be opened from the LAN IP.
  allowedDevOrigins: ["192.168.1.16"],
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
