// The data contract — mirror of pipeline/src/gisjobs/models.py.
// Single source of truth: docs/data-contract.md. Keep the two in sync.

export type Category =
  | "gis" | "remote_sensing" | "cartography"
  | "surveying" | "spatial_ds" | "geo_dev" | "other";

export type SourceType = "employer" | "ats" | "board" | "gov" | "aggregator";

export type ApplyStatus = "new" | "queued" | "applied" | "skipped" | "rejected";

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
  // Personal apply-pipeline fields
  worthScore: number;
  worthReasons: TrustReason[];
  applyStatus: ApplyStatus;
  appliedAt: string | null;
  sprintDay: number | null;
  notes: string | null;
};

export type Meta = {
  lastRefresh: string;               // ISO
  total: number;
  verifiedPct: number;               // % with a canonical employer/ATS source
  remoteCount?: number;
  newEnglandCount?: number;
  byState: Record<string, number>;   // USPS code -> job count
  byApplyStatus?: Record<string, number>;
  avgWorth?: number;
  scope?: string;
};

export type QueueSummary = {
  days: number;
  counts: Record<string, number>;
  byDay: Record<string, Array<{
    id: string;
    title: string;
    employer: string;
    worthScore: number;
    trustScore: number;
    applyStatus: ApplyStatus;
    canonicalUrl: string | null;
    remote: boolean;
    state: string | null;
  }>>;
  queued: number;
  applied: number;
  remaining: number;
  updatedAt?: string;
};

export const CATEGORY_LABELS: Record<Category, string> = {
  gis: "GIS",
  remote_sensing: "Remote Sensing",
  cartography: "Cartography",
  surveying: "Surveying",
  spatial_ds: "Spatial Data Science",
  geo_dev: "Geospatial Dev",
  other: "Other",
};

export const APPLY_STATUS_LABELS: Record<ApplyStatus, string> = {
  new: "New",
  queued: "Queued",
  applied: "Applied",
  skipped: "Skipped",
  rejected: "Rejected",
};

export const NEW_ENGLAND_STATES = ["CT", "MA", "ME", "NH", "RI", "VT"] as const;
