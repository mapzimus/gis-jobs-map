import type { Job, Meta } from "./types";

// The pipeline writes these two files — they ARE the interface (PLAN.md).
export async function loadData(): Promise<{ jobs: Job[]; meta: Meta }> {
  const [jobsRes, metaRes] = await Promise.all([
    fetch("/data/jobs.json"),
    fetch("/data/meta.json"),
  ]);
  if (!jobsRes.ok || !metaRes.ok) {
    throw new Error("Missing data files — run the pipeline to generate them.");
  }
  return { jobs: await jobsRes.json(), meta: await metaRes.json() };
}
