/** Browser-side apply status overlay (localStorage). Merges with pipeline exports. */

import type { ApplyStatus, Job } from "./types";

const STORAGE_KEY = "gisjobs.apply.v1";

export type LocalApply = {
  status: ApplyStatus;
  notes?: string;
  updatedAt: string;
};

export function loadLocalApplies(): Record<string, LocalApply> {
  if (typeof window === "undefined") return {};
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function saveLocalApply(
  jobId: string,
  status: ApplyStatus,
  notes?: string,
): void {
  if (typeof window === "undefined") return;
  const all = loadLocalApplies();
  all[jobId] = {
    status,
    notes,
    updatedAt: new Date().toISOString(),
  };
  localStorage.setItem(STORAGE_KEY, JSON.stringify(all));
}

export function mergeLocalApplies(jobs: Job[]): Job[] {
  const local = loadLocalApplies();
  return jobs.map((job) => {
    const overlay = local[job.id];
    if (!overlay) return job;
    return {
      ...job,
      applyStatus: overlay.status,
      notes: overlay.notes ?? job.notes,
      appliedAt:
        overlay.status === "applied"
          ? overlay.updatedAt
          : job.appliedAt,
    };
  });
}
