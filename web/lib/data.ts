import { asset } from "./basePath";
import type { ApplyStatus, Job, Meta, QueueSummary } from "./types";

// The data files ship inside each deploy. (An earlier build tried to fetch
// them live from raw.githubusercontent.com first, but the repo is private,
// so that request could only ever 404 and fall through to this path.)
async function fetchDataFile(name: string): Promise<Response> {
  return fetch(asset(`/data/${name}`), { cache: "no-store" });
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
