import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  devIndicators: false,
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
        "chat",
        "bibliotheque",
        "demo",
      ].map((path) => ({
        source: `/${path}/:rest*`,
        destination: `/fr/${path}/:rest*`,
        permanent: false,
      })),
      // Old links from before the rename to /chat.
      {
        source: "/assistant/:rest*",
        destination: "/fr/chat/:rest*",
        permanent: true,
      },
      {
        source: "/:lang(fr|ar)/assistant/:rest*",
        destination: "/:lang/chat/:rest*",
        permanent: true,
      },
    ]
  },
}
export default nextConfig
