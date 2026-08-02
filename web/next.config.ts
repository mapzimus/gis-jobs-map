import type { NextConfig } from "next";

// GitHub Pages serves this project from a repo subpath
// (https://<user>.github.io/<repo>/), so the build needs a basePath. It comes
// from the environment rather than being hardcoded: `npm run dev` and the
// Vercel build leave it unset and serve from "/", while the Pages workflow
// sets it to the repo name. Forks then work without editing this file.
//
// NEXT_PUBLIC_ exposes the value to client code too — see lib/basePath.ts,
// which the client-side data fetches use.
const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

const nextConfig: NextConfig = {
  // Fully static build (into `out/`) — no server, which is all Pages hosts.
  output: "export",
  basePath,
  // Emit `route/index.html` rather than `route.html` so Pages resolves paths
  // without depending on server-side redirects.
  trailingSlash: true,
};

export default nextConfig;
