"use client";

import { trustTier, TRUST_COLORS } from "@/lib/filters";
import type { ApplyStatus, Job, TrustReason } from "@/lib/types";
import {
  APPLY_STATUS_LABELS,
  CATEGORY_LABELS,
  COUNTRY_NAMES,
  EMPLOYMENT_LABELS,
  VARIANT_LABELS,
} from "@/lib/types";
import { recommendVariant, VARIANT_COLORS } from "@/lib/variant";

function Meter({ score, color }: { score: number; color: string }) {
  return (
    <div className="meter mt-1">
      <div style={{ width: `${score}%`, background: color }} />
    </div>
  );
}

function Reasons({ reasons }: { reasons: TrustReason[] }) {
  return (
    <ul className="mt-2 space-y-1">
      {reasons.map((r) => (
        <li key={r.code + r.label} className="flex items-start gap-1.5 text-[11px] leading-snug">
          <span className={r.polarity === "pos" ? "text-signal-green" : "text-signal-red"}>
            {r.polarity === "pos" ? "+" : "−"}
          </span>
          <span className="text-paper-dim">{r.label}</span>
        </li>
      ))}
    </ul>
  );
}

export default function JobDetail({
  job,
  onClose,
  onStatus,
}: {
  job: Job;
  onClose: () => void;
  onStatus: (status: ApplyStatus) => void;
}) {
  const tier = trustTier(job.trustScore);
  const { variant, reason } = recommendVariant(job);
  const where = job.remote
    ? `Remote${job.locationLabel && job.locationLabel.toLowerCase() !== "remote" ? ` · ${job.locationLabel}` : ""}`
    : job.locationLabel ??
      ([job.city, job.state].filter(Boolean).join(", ") || "Location unknown");
  const country = job.country ? COUNTRY_NAMES[job.country] ?? job.country : null;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-ink-700 px-4 py-3">
        <div className="min-w-0">
          <h2 className="font-display text-lg leading-snug text-paper">{job.title}</h2>
          <p className="mt-0.5 truncate text-sm text-muted">{job.employer}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="min-h-10 shrink-0 cursor-pointer rounded border border-ink-600 px-3 py-2 font-mono text-xs text-muted hover:text-paper"
        >
          close
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 text-sm">
        <a
          href={job.canonicalUrl ?? job.sourceUrl}
          target="_blank"
          rel="noreferrer"
          className="block w-full rounded bg-brass-400 py-2 text-center font-mono text-sm font-semibold text-ink-950 hover:bg-brass-300"
        >
          apply at source ↗
        </a>
        {!job.canonicalUrl && (
          <p className="mt-1.5 text-[11px] text-signal-amber">
            No canonical employer source found — treat with caution.
          </p>
        )}

        <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 font-mono text-[11px]">
          <div>
            <span className="text-muted">where </span>
            <span className="text-paper-dim">{where}</span>
          </div>
          {country && (
            <div>
              <span className="text-muted">country </span>
              <span className="text-paper-dim">{country}</span>
            </div>
          )}
          <div>
            <span className="text-muted">lane </span>
            <span className="text-paper-dim">{CATEGORY_LABELS[job.category]}</span>
          </div>
          {job.employmentType && (
            <div>
              <span className="text-muted">type </span>
              <span className="text-paper-dim">{EMPLOYMENT_LABELS[job.employmentType]}</span>
            </div>
          )}
          {(job.salaryMin ?? job.salaryMax) !== null && (
            <div className="col-span-2">
              <span className="text-muted">salary </span>
              <span className="text-paper-dim">
                {job.salaryMin ? `$${job.salaryMin.toLocaleString()}` : "?"} –{" "}
                {job.salaryMax ? `$${job.salaryMax.toLocaleString()}` : "?"}
              </span>
            </div>
          )}
          {job.postedDate && (
            <div>
              <span className="text-muted">posted </span>
              <span className="text-paper-dim">{job.postedDate}</span>
            </div>
          )}
        </div>

        <div className="mt-4 rounded border border-ink-700 bg-ink-900 p-3" title={reason}>
          <div className="flex items-center gap-2">
            <span
              className="rounded-sm px-1.5 py-0.5 font-mono text-[11px] font-semibold text-ink-950"
              style={{ background: VARIANT_COLORS[variant] }}
            >
              {variant}
            </span>
            <span className="font-mono text-[11px] text-paper-dim">
              start from the {VARIANT_LABELS[variant]} resume
            </span>
          </div>
          <p className="mt-1.5 text-[11px] leading-snug text-muted">
            {reason}. Run{" "}
            <code className="rounded bg-ink-700 px-1 font-mono text-[10px] text-brass-300">
              gisjobs tailor {job.id}
            </code>{" "}
            for the full brief with accuracy guardrails.
          </p>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4">
          <div>
            <div className="flex items-baseline justify-between font-mono text-[11px]">
              <span className="uppercase tracking-wider text-muted">trust</span>
              <span style={{ color: TRUST_COLORS[tier] }}>{job.trustScore}</span>
            </div>
            <Meter score={job.trustScore} color={TRUST_COLORS[tier]} />
            <Reasons reasons={job.trustReasons} />
          </div>
          <div>
            <div className="flex items-baseline justify-between font-mono text-[11px]">
              <span className="uppercase tracking-wider text-muted">worth</span>
              <span className="text-brass-300">{job.worthScore}</span>
            </div>
            <Meter score={job.worthScore} color="var(--color-brass-400)" />
            <Reasons reasons={job.worthReasons} />
          </div>
        </div>

        {job.description && (
          <div className="mt-4">
            <h3 className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted">
              posting
            </h3>
            <p className="mt-1.5 whitespace-pre-wrap text-[12px] leading-relaxed text-paper-dim">
              {job.description.slice(0, 2600)}
              {job.description.length > 2600 ? "…" : ""}
            </p>
          </div>
        )}
      </div>

      <div className="border-t border-ink-700 p-3">
        <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-muted">
          mark: {APPLY_STATUS_LABELS[job.applyStatus]}
        </div>
        <div className="grid grid-cols-4 gap-1.5 font-mono text-[11px]">
          {(["queued", "applied", "skipped", "rejected"] as ApplyStatus[]).map((s) => (
            <button
              key={s}
              onClick={() => onStatus(s)}
              className={`cursor-pointer rounded border py-1.5 capitalize ${
                job.applyStatus === s
                  ? "border-brass-400 bg-brass-400/15 text-brass-300"
                  : "border-ink-600 text-paper-dim hover:border-ink-400"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
