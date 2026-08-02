import type { ApplyStatus, Category, Job } from "./types";
import { NEW_ENGLAND_STATES } from "./types";

export type Filters = {
  categories: Category[];     // empty = all
  minTrust: number;           // the trust slider, 0-100
  minWorth: number;           // worth slider for apply priority
  remoteOnly: boolean;
  newEnglandOnly: boolean;    // on-site/hybrid NE (remote still shown unless remoteOnly)
  minSalary: number | null;   // null = any
  state: string | null;       // USPS code
  applyStatus: ApplyStatus | null;  // null = all
  sprintDay: number | null;   // 1-7, null = all
};

export const DEFAULT_FILTERS: Filters = {
  categories: [],
  minTrust: 55,
  minWorth: 50,
  remoteOnly: false,
  newEnglandOnly: false,
  minSalary: null,
  state: null,
  applyStatus: null,
  sprintDay: null,
};

export function applyFilters(jobs: Job[], f: Filters): Job[] {
  const ne = new Set<string>(NEW_ENGLAND_STATES);
  return jobs.filter((job) => {
    if (job.trustScore < f.minTrust) return false;
    if ((job.worthScore ?? 0) < f.minWorth) return false;
    if (f.categories.length > 0 && !f.categories.includes(job.category)) return false;
    if (f.remoteOnly && !job.remote) return false;
    if (f.newEnglandOnly) {
      const isNe = !!job.state && ne.has(job.state);
      if (!isNe && !job.remote) return false;
      if (job.remote && !isNe) return false; // "NE only" excludes pure-remote elsewhere
    }
    if (f.state && job.state !== f.state) return false;
    if (f.minSalary !== null) {
      const best = job.salaryMax ?? job.salaryMin;
      if (best === null || best < f.minSalary) return false;
    }
    if (f.applyStatus && (job.applyStatus ?? "new") !== f.applyStatus) return false;
    if (f.sprintDay !== null && job.sprintDay !== f.sprintDay) return false;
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
