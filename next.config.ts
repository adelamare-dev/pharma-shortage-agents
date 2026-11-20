import type { NextConfig } from "next";

// The CopilotKit runtime reads this when it is first imported, so it is set
// here rather than in an env file that a fresh clone would not have.
process.env.COPILOTKIT_TELEMETRY_DISABLED ??= "true";

// AGENTS.md carries its own pointer to the bundled Next.js docs, so `next dev`
// must not manage a block in that file.
const nextConfig: NextConfig = {
  agentRules: false,
  // No script directive on purpose: a nonce-based policy would force every page
  // to render dynamically.
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          {
            key: "Content-Security-Policy",
            value: "img-src 'self' data: blob:; frame-ancestors 'none'",
          },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default nextConfig;
