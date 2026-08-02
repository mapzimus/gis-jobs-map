/** Prefix for static assets fetched at runtime.
 *
 * `basePath` in next.config.ts rewrites `<Link>` hrefs and bundled asset URLs,
 * but it does NOT touch a hand-written `fetch("/data/jobs.json")` — that stays
 * absolute and 404s once the site is served from a repo subpath on GitHub
 * Pages. Every runtime fetch of a file in `public/` goes through this.
 *
 * NEXT_PUBLIC_BASE_PATH is inlined at build time, so this is a constant in the
 * bundle and empty for local dev.
 */
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

/** Resolve a `public/`-relative path against the deployment's base path. */
export function asset(path: string): string {
  return `${BASE_PATH}${path.startsWith("/") ? path : `/${path}`}`;
}
