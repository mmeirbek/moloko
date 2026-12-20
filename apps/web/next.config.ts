import path from "node:path";

import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

// Dev only: `next dev` forwards /api/* to the FastAPI server. In production the
// reverse proxy (Caddy) routes /api/* and /ws/* to the backend instead.
const apiProxyTarget = process.env.API_PROXY_TARGET;

const nextConfig: NextConfig = {
  output: "standalone",
  // Monorepo: trace dependencies from the repository root.
  outputFileTracingRoot: path.join(__dirname, "../.."),
  poweredByHeader: false,
  reactStrictMode: true,
  // The subagents' office (2026-11-02) and the pixel office (2026-12-19) are gone: old links
  // open the run, or the same agent page under /agents.
  async redirects() {
    return [
      {
        source: "/office/subagents",
        has: [{ type: "query", key: "run", value: "(?<run>[0-9a-f-]{36})" }],
        destination: "/runs/:run",
        permanent: false,
      },
      { source: "/office/subagents", destination: "/agents", permanent: false },
      // Integrations are a section of the settings; the schedule, a tab of the office for a day,
      // is its own section again (#128).
      { source: "/office/schedules", destination: "/schedules", permanent: false },
      { source: "/integrations", destination: "/settings/integrations", permanent: false },
      { source: "/office", destination: "/agents", permanent: false },
      { source: "/office/agents/:path*", destination: "/agents/:path*", permanent: false },
      // Memory is its own place in the left bar (2026-12-20), no longer a section of the settings.
      { source: "/settings/memory", destination: "/memory", permanent: false },
    ];
  },
  async rewrites() {
    if (!apiProxyTarget) return [];
    return [{ source: "/api/:path*", destination: `${apiProxyTarget}/api/:path*` }];
  },
};

export default withNextIntl(nextConfig);
