// R1-R4 resume-variant recommendation — TS mirror of pipeline tailor.py.
// Duplicated on purpose: the UI must label EVERY job (not just queue rows),
// and the mapping is four branches over stable fields.

import type { Job } from "./types";

const MUNICIPAL_RE =
  /\b(town of|city of|county|commonwealth of|state of|regional planning|planning commission|council of governments|metropolitan planning|transit authority|water authority|public schools)\b/i;

export function recommendVariant(job: Job): {
  variant: "R1" | "R2" | "R3" | "R4";
  reason: string;
} {
  const publicSector =
    job.sourceType === "gov" || MUNICIPAL_RE.test(job.employer ?? "");
  const cat = job.category;

  if (cat === "data_analytics" || cat === "spatial_ds") {
    return { variant: "R3", reason: "Data/analytics title — SQL/R/Python + stats" };
  }
  if (cat === "ai_software") {
    return {
      variant: "R4",
      reason: "AI / LLM / SaaS / full-stack — howe2math, TappyMaps, LLM work",
    };
  }
  if (cat === "geo_dev") {
    return { variant: "R4", reason: "Geo engineering — shipped products + APIs" };
  }
  if (cat === "planning_environment") {
    return publicSector
      ? { variant: "R1", reason: "Public-sector planning — municipal framing" }
      : { variant: "R2", reason: "Planning at a firm — consulting framing" };
  }
  if (cat === "emergency_management") {
    // Lead with Homeland Security B.S., 10 FEMA ICS certs, Red Cross
    // disaster planning — and most of these employers are public sector.
    return { variant: "R1", reason: "Emergency mgmt — FEMA/ICS certs + HLS degree" };
  }
  if (cat === "utilities") {
    return { variant: "R2", reason: "Utility network/asset GIS — industry framing" };
  }
  return publicSector
    ? { variant: "R1", reason: "Public-sector geospatial — municipal framing" }
    : { variant: "R2", reason: "Industry geospatial — consulting framing" };
}

export const VARIANT_COLORS: Record<string, string> = {
  R1: "#6fd0c2", // lagoon — municipal
  R2: "#d9a441", // brass — consulting
  R3: "#9db4e8", // chart blue — data
  R4: "#e8a2d0", // magenta — dev
};
