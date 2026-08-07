// The data contract — mirror of pipeline/src/gisjobs/models.py.
// Single source of truth: docs/data-contract.md. Keep the two in sync.

export type Category =
  | "gis" | "remote_sensing" | "cartography"
  | "surveying" | "spatial_ds" | "geo_dev"
  | "data_analytics" | "planning_environment"
  | "emergency_management" | "utilities" | "ai_software" | "other";

export type SourceType = "employer" | "ats" | "board" | "gov" | "aggregator";

export type ApplyStatus = "new" | "queued" | "applied" | "skipped" | "rejected";

export type EmploymentType =
  | "full_time" | "part_time" | "contract"
  | "freelance" | "internship" | "temporary";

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
  atsVendor: string | null;
  city: string | null;
  state: string | null;   // 2-letter USPS; null when remote/unknown
  country: string | null; // ISO-3166-1 alpha-2 ("US","FI"); null unknown
  locationLabel: string | null; // raw location text as the source stated it
  lat: number | null;
  lng: number | null;
  remote: boolean;
  employmentType: EmploymentType | null;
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
  notes: string | null;
};

export type Meta = {
  lastRefresh: string;               // ISO
  total: number;
  verifiedPct: number;               // % with a canonical employer/ATS source
  remoteCount?: number;
  newEnglandCount?: number;
  intlRemoteCount?: number;
  contractCount?: number;
  byState: Record<string, number>;   // USPS code -> job count
  byCountry?: Record<string, number>;  // ISO2 -> job count
  byCategory?: Record<string, number>;
  byApplyStatus?: Record<string, number>;
  avgWorth?: number;
  scope?: string;
};

export type QueueRow = {
  id: string;
  title: string;
  employer: string;
  worthScore: number;
  trustScore: number;
  applyStatus: ApplyStatus;
  canonicalUrl: string | null;
  sourceUrl: string;
  remote: boolean;
  state: string | null;
  country: string | null;
  city: string | null;
  category: Category;
  employmentType: EmploymentType | null;
  salaryMin: number | null;
  salaryMax: number | null;
  resumeVariant: "R1" | "R2" | "R3" | "R4";
  resumeVariantReason: string;
  notes: string | null;
};

export type QueueSummary = {
  counts: Record<string, number>;
  queued: number;
  applied: number;
  remaining: number;
  updatedAt?: string;
  jobs: QueueRow[];
};

export const CATEGORY_LABELS: Record<Category, string> = {
  gis: "GIS",
  remote_sensing: "Remote Sensing",
  cartography: "Cartography",
  surveying: "Surveying",
  spatial_ds: "Spatial Data Sci",
  geo_dev: "Geo Dev",
  data_analytics: "Data & Analytics",
  planning_environment: "Planning & Env",
  emergency_management: "Emergency Mgmt",
  utilities: "Utilities",
  ai_software: "AI / SaaS / LLM",
  other: "Other",
};

export const EMPLOYMENT_LABELS: Record<EmploymentType, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  freelance: "Freelance",
  internship: "Internship",
  temporary: "Temp",
};

export const APPLY_STATUS_LABELS: Record<ApplyStatus, string> = {
  new: "New",
  queued: "Queued",
  applied: "Applied",
  skipped: "Skipped",
  rejected: "Rejected",
};

// The R1-R4 lane-tuned resume variants (docs/search-profile.md).
export const VARIANT_LABELS: Record<string, string> = {
  R1: "Municipal / Public GIS",
  R2: "Engineering / Consulting",
  R3: "Data / BA",
  R4: "AI / Full-stack",
};

export const NEW_ENGLAND_STATES = ["CT", "MA", "ME", "NH", "RI", "VT"] as const;

// Country code -> display name for the handful the corpus actually sees.
export const COUNTRY_NAMES: Record<string, string> = {
  US: "United States", CA: "Canada", GB: "United Kingdom", IE: "Ireland",
  DE: "Germany", FR: "France", ES: "Spain", PT: "Portugal", IT: "Italy",
  NL: "Netherlands", BE: "Belgium", CH: "Switzerland", AT: "Austria",
  DK: "Denmark", SE: "Sweden", NO: "Norway", FI: "Finland", IS: "Iceland",
  EE: "Estonia", LV: "Latvia", LT: "Lithuania", PL: "Poland", CZ: "Czechia",
  GR: "Greece", UA: "Ukraine", TR: "Türkiye", MX: "Mexico", BR: "Brazil",
  AR: "Argentina", CL: "Chile", CO: "Colombia", JP: "Japan", KR: "South Korea",
  SG: "Singapore", IN: "India", AU: "Australia", NZ: "New Zealand",
  IL: "Israel", AE: "UAE", ZA: "South Africa", KE: "Kenya", NG: "Nigeria",
};
