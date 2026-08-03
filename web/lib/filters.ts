import type { ApplyStatus, Category, EmploymentType, Job } from "./types";
import { NEW_ENGLAND_STATES } from "./types";

export type Workplace = "any" | "remote" | "onsite";

export type Filters = {
  q: string;                  // free-text search over title + employer
  categories: Category[];     // empty = all
  minTrust: number;           // the trust slider, 0-100
  minWorth: number;           // worth slider for apply priority
  workplace: Workplace;
  newEnglandOnly: boolean;    // on-site/hybrid NE only
  contractOnly: boolean;      // contract / freelance / temp gigs
  minSalary: number | null;   // null = any
  state: string | null;       // USPS code
  country: string | null;     // ISO2
  applyStatus: ApplyStatus | null;  // null = all
};

export const DEFAULT_FILTERS: Filters = {
  q: "",
  categories: [],
  minTrust: 55,
  minWorth: 50,
  workplace: "any",
  newEnglandOnly: false,
  contractOnly: false,
  minSalary: null,
  state: null,
  country: null,
  applyStatus: null,
};

const CONTRACT_TYPES: ReadonlySet<EmploymentType> = new Set([
  "contract", "freelance", "temporary",
]);

export function applyFilters(jobs: Job[], f: Filters): Job[] {
  const ne = new Set<string>(NEW_ENGLAND_STATES);
  const q = f.q.trim().toLowerCase();
  return jobs.filter((job) => {
    if (job.trustScore < f.minTrust) return false;
    if ((job.worthScore ?? 0) < f.minWorth) return false;
    if (f.categories.length > 0 && !f.categories.includes(job.category)) return false;
    if (f.workplace === "remote" && !job.remote) return false;
    if (f.workplace === "onsite" && job.remote) return false;
    if (f.newEnglandOnly) {
      if (!(job.state && ne.has(job.state))) return false;
    }
    if (f.contractOnly) {
      if (!job.employmentType || !CONTRACT_TYPES.has(job.employmentType)) return false;
    }
    if (f.state && job.state !== f.state) return false;
    if (f.country && job.country !== f.country) return false;
    if (f.minSalary !== null) {
      const best = job.salaryMax ?? job.salaryMin;
      if (best === null || best < f.minSalary) return false;
    }
    if (f.applyStatus && (job.applyStatus ?? "new") !== f.applyStatus) return false;
    if (q) {
      const hay = `${job.title} ${job.employer}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

// Shared trust-tier styling: red < 40 <= amber < 70 <= green.
// Tuned for the dark chart-room surface (#0b1020-family).
export function trustTier(score: number): "low" | "mid" | "high" {
  if (score < 40) return "low";
  if (score < 70) return "mid";
  return "high";
}

export const TRUST_COLORS: Record<"low" | "mid" | "high", string> = {
  low: "#e5484d",
  mid: "#d9a441",
  high: "#46a758",
};
