import type { Category, Job } from "./types";

export type Filters = {
  categories: Category[];     // empty = all
  minTrust: number;           // the trust slider, 0-100
  remoteOnly: boolean;
  minSalary: number | null;   // null = any (jobs without salary data pass)
  state: string | null;       // USPS code, set from the sidebar or choropleth click
};

export const DEFAULT_FILTERS: Filters = {
  categories: [],
  minTrust: 0,
  remoteOnly: false,
  minSalary: null,
  state: null,
};

export function applyFilters(jobs: Job[], f: Filters): Job[] {
  return jobs.filter((job) => {
    if (job.trustScore < f.minTrust) return false;
    if (f.categories.length > 0 && !f.categories.includes(job.category)) return false;
    if (f.remoteOnly && !job.remote) return false;
    if (f.state && job.state !== f.state) return false;
    if (f.minSalary !== null) {
      const best = job.salaryMax ?? job.salaryMin;
      if (best === null || best < f.minSalary) return false;
    }
    return true;
  });
}

// Shared trust-tier styling: red < 40 <= amber < 70 <= green.
export function trustTier(score: number): "low" | "mid" | "high" {
  if (score < 40) return "low";
  if (score < 70) return "mid";
  return "high";
}

export const TRUST_COLORS: Record<"low" | "mid" | "high", string> = {
  low: "#dc2626",
  mid: "#d97706",
  high: "#16a34a",
};
