import type { NextConfig } from "next";

// The browser talks to /api on the same origin; Next forwards it to the FastAPI service.
const config: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${process.env.API_URL ?? "http://localhost:8000"}/api/:path*` }];
  },
};
export default config;
