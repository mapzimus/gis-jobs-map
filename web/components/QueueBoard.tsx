"use client";

import { trustTier, TRUST_COLORS } from "@/lib/filters";
import type { ApplyStatus, Job } from "@/lib/types";
import { APPLY_STATUS_LABELS, CATEGORY_LABELS, EMPLOYMENT_LABELS } from "@/lib/types";
import { recommendVariant, VARIANT_COLORS } from "@/lib/variant";

const STATUS_ORDER: Record<ApplyStatus, number> = {
  queued: 0, new: 1, applied: 2, skipped: 3, rejected: 4,
};

function salaryLabel(job: Job): string | null {
  if (job.salaryMin === null && job.salaryMax === null) return null;
  const fmt = (n: number) => `$${Math.round(n / 1000)}k`;
  if (job.salaryMin !== null && job.salaryMax !== null)
    return `${fmt(job.salaryMin)}–${fmt(job.salaryMax)}`;
  return fmt((job.salaryMin ?? job.salaryMax)!);
}

export default function QueueBoard({
  jobs,
  selectedId,
  onSelect,
  onStatus,
}: {
  jobs: Job[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onStatus: (id: string, status: ApplyStatus) => void;
}) {
  const rows = [...jobs].sort(
    (a, b) =>
      STATUS_ORDER[a.applyStatus] - STATUS_ORDER[b.applyStatus] ||
      b.worthScore - a.worthScore,
  );
  const applied = jobs.filter((j) => j.applyStatus === "applied").length;

  return (
    <div className="h-full overflow-y-auto graticule">
      <div className="mx-auto max-w-4xl px-6 py-8">
        <header className="rise mb-6 flex items-end justify-between">
          <div>
            <h2 className="font-display text-3xl text-paper">Apply queue</h2>
            <p className="mt-1 text-sm text-muted">
              Worth-ranked, no schedule — work down the list, mark as you go.
            </p>
          </div>
          <div className="text-right font-mono text-xs text-muted">
            <span className="text-signal-green">{applied}</span> applied ·{" "}
            <span className="text-brass-300">{rows.length}</span> total
          </div>
        </header>

        <ol className="space-y-3">
          {rows.map((job, i) => {
            const { variant, reason } = recommendVariant(job);
            const tier = trustTier(job.trustScore);
            const salary = salaryLabel(job);
            const done = job.applyStatus !== "new" && job.applyStatus !== "queued";
            return (
              <li
                key={job.id}
                className={`rise rounded-lg border bg-ink-850 transition-colors ${
                  selectedId === job.id
                    ? "border-brass-400/70 brass-edge"
                    : "border-ink-700 hover:border-ink-400"
                } ${done ? "opacity-55" : ""}`}
                style={{ animationDelay: `${Math.min(i, 12) * 40}ms` }}
              >
                <div className="flex flex-col gap-3 p-4 sm:flex-row sm:items-stretch sm:gap-4">
                  <div className="flex w-auto shrink-0 flex-row items-baseline gap-2 font-mono sm:w-10 sm:flex-col sm:items-center sm:justify-center">
                    <span className="text-lg text-brass-300">{job.worthScore}</span>
                    <span className="text-[9px] uppercase tracking-wider text-muted">
                      worth
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => onSelect(job.id)}
                    className="min-w-0 flex-1 cursor-pointer text-left"
                  >
                    <div className="flex flex-wrap items-baseline gap-x-2">
                      <span className="truncate font-medium text-paper">
                        {job.title}
                      </span>
                      <span className="truncate text-sm text-muted">
                        @ {job.employer}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] text-paper-dim">
                      <span
                        className="rounded-sm px-1.5 py-0.5 font-semibold text-ink-950"
                        style={{ background: VARIANT_COLORS[variant] }}
                        title={reason}
                      >
                        {variant}
                      </span>
                      <span>{CATEGORY_LABELS[job.category]}</span>
                      {job.remote ? (
                        <span className="text-lagoon-300">
                          remote{job.country && job.country !== "US" ? ` · ${job.country}` : ""}
                        </span>
                      ) : (
                        <span>
                          {[job.city, job.state].filter(Boolean).join(", ")}
                        </span>
                      )}
                      {job.employmentType && job.employmentType !== "full_time" && (
                        <span className="text-brass-300">
                          {EMPLOYMENT_LABELS[job.employmentType]}
                        </span>
                      )}
                      {salary && <span>{salary}</span>}
                      <span style={{ color: TRUST_COLORS[tier] }}>
                        trust {job.trustScore}
                      </span>
                      {job.applyStatus !== "new" && (
                        <span className="uppercase tracking-wide text-muted">
                          {APPLY_STATUS_LABELS[job.applyStatus]}
                        </span>
                      )}
                    </div>
                  </button>
                  <div className="flex shrink-0 flex-row items-center justify-end gap-2 sm:flex-col sm:items-end sm:justify-between">
                    <a
                      href={job.canonicalUrl ?? job.sourceUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex min-h-10 items-center rounded border border-brass-500/60 px-3 py-2 font-mono text-[11px] text-brass-300 hover:bg-brass-400 hover:text-ink-950"
                    >
                      apply ↗
                    </a>
                    {!done && (
                      <div className="flex gap-1 font-mono text-[10px]">
                        <button
                          type="button"
                          onClick={() => onStatus(job.id, "applied")}
                          className="min-h-10 rounded border border-ink-600 px-2.5 py-2 text-signal-green hover:bg-ink-700"
                        >
                          ✓ applied
                        </button>
                        <button
                          type="button"
                          onClick={() => onStatus(job.id, "skipped")}
                          className="min-h-10 rounded border border-ink-600 px-2.5 py-2 text-muted hover:bg-ink-700"
                        >
                          skip
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
        {rows.length === 0 && (
          <p className="mt-16 text-center text-sm text-muted">
            Nothing in scope — loosen the filters or run a refresh.
          </p>
        )}
      </div>
    </div>
  );
}
