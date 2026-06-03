# Data contract — the `Job` record

The pipeline and the web app share exactly one interface: a list of `Job`
records written to `web/public/data/jobs.json`. The pipeline emits **camelCase**
JSON (via Pydantic field aliases); the web app reads it as the TypeScript type
below. **Keep the two in sync** — this file is the single source of truth.

## Python (pipeline) — `pipeline/src/gisjobs/models.py`

Pydantic v2 model `Job`. Serialize with `model_dump(by_alias=True)` to get
camelCase keys that match the TypeScript type.

## TypeScript (web) — `web/lib/types.ts`

```ts
export type Category =
  | "gis" | "remote_sensing" | "cartography"
  | "surveying" | "spatial_ds" | "geo_dev" | "other";

export type SourceType = "employer" | "ats" | "board" | "gov" | "aggregator";

export type TrustReason = {
  code: string;       // machine code, e.g. "verified_source"
  label: string;      // human label, e.g. "Verified on employer ATS"
  polarity: "pos" | "neg";
  weight: number;     // signed points contributed
};

export type Job = {
  id: string;             // stable hash of canonicalUrl (fallback: employer+title+state)
  title: string;
  employer: string;
  category: Category;
  sourceUrl: string;      // where we DISCOVERED it
  canonicalUrl: string | null;  // the REAL employer/ATS posting — the heart of the project
  sourceType: SourceType;
  atsVendor: string | null;     // greenhouse | lever | ashby | workday | icims | smartrecruiters | null
  city: string | null;
  state: string | null;   // 2-letter USPS; null when remote/unknown
  lat: number | null;
  lng: number | null;
  remote: boolean;
  salaryMin: number | null;
  salaryMax: number | null;
  postedDate: string | null;    // ISO 8601
  firstSeen: string;            // ISO — when OUR pipeline first saw it (ghost-job signal)
  description: string;
  trustScore: number;           // 0–100
  trustReasons: TrustReason[];
};
```

## `meta.json` (sidecar, for the choropleth + stats bar)

```ts
export type Meta = {
  lastRefresh: string;               // ISO
  total: number;
  verifiedPct: number;               // % with a canonical employer/ATS source
  byState: Record<string, number>;   // USPS code -> job count, drives the choropleth
};
```
