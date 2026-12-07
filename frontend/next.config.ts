import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  turbopack: { resolveAlias: { clsx: "cn", "tailwind-merge": "cn" } },
  async redirects() {
    return [
      { source: "/", destination: "/fr", permanent: false },
      ...[
        "sign-in",
        "sign-up",
        "login",
        "signup",
        "admin",
        "assistant",
        "bibliotheque",
        "demo",
      ].map((path) => ({
        source: `/${path}/:rest*`,
        destination: `/fr/${path}/:rest*`,
        permanent: false,
      })),
      { source: "/chat", destination: "/fr/assistant", permanent: false },
    ]
  },
}
export default nextConfig
