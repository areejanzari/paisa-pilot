import type { NextConfig } from "next";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  // Next copies a passed-through request body up to this size (default 10 MB) and silently cuts
  // off the rest. The API accepts a 20 MB statement plus 64 KB of form fields.
  //
  // The pass-through also gives up after 30 s (proxyTimeout, in milliseconds). A first upload
  // categorises the whole statement in the same request, and /chat can be slow too.
  experimental: { proxyClientMaxBodySize: "21mb", proxyTimeout: 180_000 },

  allowedDevOrigins: ["127.0.0.1"],
  // The browser only ever talks to this site; /api/* is passed through to FastAPI.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
