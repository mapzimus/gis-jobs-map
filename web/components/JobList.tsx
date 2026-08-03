"use client";

import { trustTier, TRUST_COLORS } from "@/lib/filters";
import type { Job } from "@/lib/types";
import { CATEGORY_LABELS, EMPLOYMENT_LABELS } from "@/lib/types";
import { recommendVariant, VARIANT_COLORS } from "@/lib/variant";

export default function JobList({
  jobs,
  selectedId,
  onSelect,
}: {
  jobs: Job[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const sorted = [...jobs].sort((a, b) => b.worthScore - a.worthScore);
  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-ink-700 px-4 py-3 font-mono text-[11px] uppercase tracking-wider text-muted">
        {sorted.length} in view · by worth
      </div>
      <ul className="min-h-0 flex-1 divide-y divide-ink-700/70 overflow-y-auto">
        {sorted.map((job) => {
          const tier = trustTier(job.trustScore);
          const { variant } = recommendVariant(job);
          return (
            <li key={job.id}>
              <button
                onClick={() => onSelect(job.id)}
                className={`w-full cursor-pointer px-4 py-3 text-left transition-colors hover:bg-ink-800 ${
                  selectedId === job.id ? "bg-ink-800 brass-edge" : ""
                }`}
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-[13px] font-medium text-paper">
                    {job.title}
                  </span>
                  <span className="shrink-0 font-mono text-xs text-brass-300">
                    {job.worthScore}
                  </span>
                </div>
                <div className="mt-0.5 truncate text-xs text-muted">{job.employer}</div>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[10px] text-paper-dim">
                  <span
                    className="rounded-sm px-1 font-semibold text-ink-950"
                    style={{ background: VARIANT_COLORS[variant] }}
                  >
                    {variant}
                  </span>
                  <span>{CATEGORY_LABELS[job.category]}</span>
                  {job.remote ? (
                    <span className="text-lagoon-300">
                      remote{job.country && job.country !== "US" ? ` ${job.country}` : ""}
                    </span>
                  ) : (
                    <span>{[job.city, job.state].filter(Boolean).join(", ")}</span>
                  )}
                  {job.employmentType && job.employmentType !== "full_time" && (
                    <span className="text-brass-300">
                      {EMPLOYMENT_LABELS[job.employmentType]}
                    </span>
                  )}
                  <span style={{ color: TRUST_COLORS[tier] }}>t{job.trustScore}</span>
                </div>
              </button>
            </li>
          );
        })}
      </ul>
      {sorted.length === 0 && (
        <p className="px-4 py-8 text-center text-xs text-muted">
          Nothing matches these filters.
        </p>
      )}
    </div>
  );
}
