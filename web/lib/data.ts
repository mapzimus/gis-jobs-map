import { asset } from "./basePath";
import type { ApplyStatus, Job, Meta, QueueSummary } from "./types";

// The pipeline writes these files — they ARE the interface (PLAN.md).
export async function loadData(): Promise<{
  jobs: Job[];
  meta: Meta;
  queue: QueueSummary | null;
}> {
  const [jobsRes, metaRes, queueRes] = await Promise.all([
    fetch(asset("/data/jobs.json")),
    fetch(asset("/data/meta.json")),
    fetch(asset("/data/queue.json")),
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
