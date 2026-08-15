import { asset } from "./basePath";
import type { ApplyStatus, Job, Meta, QueueSummary } from "./types";

/**
 * Prefer the live pipeline export on GitHub so mapzimus.com/gis-jobs stays
 * fresh after Actions refresh without re-vendoring the whole app into lab.
 * Fall back to the snapshot baked into this deploy (public/data).
 */
const LIVE_DATA_ORIGIN = (
  process.env.NEXT_PUBLIC_DATA_ORIGIN ??
  "https://raw.githubusercontent.com/mapzimus/gis-jobs-map/main/web/public/data"
).replace(/\/$/, "");

async function fetchDataFile(name: string): Promise<Response> {
  const liveUrl = `${LIVE_DATA_ORIGIN}/${name}`;
  try {
    const live = await fetch(liveUrl, { cache: "no-store" });
    if (live.ok) return live;
  } catch {
    // offline / CORS / network — use the vendored snapshot
  }
  return fetch(asset(`/data/${name}`));
}

// The pipeline writes these files — they ARE the interface (PLAN.md).
export async function loadData(): Promise<{
  jobs: Job[];
  meta: Meta;
  queue: QueueSummary | null;
}> {
  const [jobsRes, metaRes, queueRes] = await Promise.all([
    fetchDataFile("jobs.json"),
    fetchDataFile("meta.json"),
    fetchDataFile("queue.json"),
  ]);
  if (!jobsRes.ok || !metaRes.ok) {
    throw new Error("Missing data files — run the pipeline to generate them.");
  }
  const jobs: Job[] = await jobsRes.json();
  // Backfill fields for exports that predate the current contract.
  const normalized = jobs.map((j) => ({
    ...j,
    country: j.country ?? null,
    locationLabel: j.locationLabel ?? null,
    employmentType: j.employmentType ?? null,
    worthScore: j.worthScore ?? 0,
    worthReasons: j.worthReasons ?? [],
    applyStatus: (j.applyStatus ?? "new") as ApplyStatus,
    appliedAt: j.appliedAt ?? null,
    notes: j.notes ?? null,
  }));
  return {
    jobs: normalized,
    meta: await metaRes.json(),
    queue: queueRes.ok ? await queueRes.json() : null,
  };
}
