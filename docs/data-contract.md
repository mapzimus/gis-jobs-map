# Data contract — the `Job` record

The pipeline and the web app share one interface: `Job` records in
`web/public/data/jobs.json`. Serialize Python with `model_dump(by_alias=True)`
(camelCase). **Keep Python + TypeScript in sync.**

Personal-hunt additions: `worthScore`, `applyStatus`, `sprintDay`.

## TypeScript — `web/lib/types.ts`

```ts
export type Category =
  | "gis" | "remote_sensing" | "cartography"
  | "surveying" | "spatial_ds" | "geo_dev"
  | "data_analytics" | "planning_environment"
  | "emergency_management" | "utilities" | "ai_software" | "other";

export type SourceType = "employer" | "ats" | "board" | "gov" | "aggregator";
export type ApplyStatus = "new" | "queued" | "applied" | "skipped" | "rejected";

export type TrustReason = {
  code: string;
  label: string;
  polarity: "pos" | "neg";
  weight: number;
};

export type Job = {
  id: string;
  title: string;
  employer: string;
  category: Category;
  sourceUrl: string;
  canonicalUrl: string | null;
  sourceType: SourceType;
  atsVendor: string | null;
  city: string | null;
  state: string | null;       // USPS; null when remote/unknown
  lat: number | null;
  lng: number | null;
  remote: boolean;
  salaryMin: number | null;
  salaryMax: number | null;
  postedDate: string | null;
  firstSeen: string;
  description: string;
  trustScore: number;
  trustReasons: TrustReason[];
  worthScore: number;
  worthReasons: TrustReason[];
  applyStatus: ApplyStatus;
  appliedAt: string | null;
  sprintDay: number | null;   // 1..7 in the apply sprint
  notes: string | null;
};

export type Meta = {
  lastRefresh: string;
  total: number;
  verifiedPct: number;
  remoteCount: number;
  newEnglandCount: number;
  byState: Record<string, number>;
  byApplyStatus: Record<string, number>;
  avgWorth: number;
  scope: "new_england_plus_remote";
};
```

## Sidecars

- `meta.json` — refresh stats for the header bar
- `queue.json` — 7-day sprint board (`byDay`, counts, job summaries)

## Scope rule

A job is exported only when `remote === true` **or** `state` ∈
`{CT, MA, ME, NH, RI, VT}`.

---

## Revision 2026-08-02 — worldwide remote + broadened lanes

The overhaul (see docs/search-profile.md) changed the contract:

- **New `Job` fields**: `country` (ISO-3166-1 alpha-2; null unknown),
  `locationLabel` (raw source location text), `employmentType`
  (`full_time | part_time | contract | freelance | internship | temporary | null`).
- **New categories**: `data_analytics`, `planning_environment` — Max's
  documented non-geo lanes. Geo categories win when both match.
- **Removed**: `sprintDay` (the 7-day sprint scheduler is gone; the queue is
  worth-ranked with no schedule).
- **`meta.json` additions**: `intlRemoteCount`, `contractCount`, `byCountry`,
  `byCategory`; `scope` is now `new_england_plus_remote_worldwide`.
- **`queue.json`**: flat `jobs` list (queued first, then by worth), each row
  carrying `resumeVariant` (R1–R4) + `resumeVariantReason`; no `byDay`.
- Non-remote jobs with a non-US `country` are OUT of scope (cannot relocate);
  remote jobs keep any country and pin at the employer-country centroid.
