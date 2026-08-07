"use client";

import type { Job, Meta } from "@/lib/types";
import { CATEGORY_LABELS, COUNTRY_NAMES } from "@/lib/types";

// Single-series bars: one hue, identity carried by position + label (no
// legend needed), values direct-labeled at the bar end.
function BarRows({
  title,
  data,
  accent = "var(--color-brass-400)",
}: {
  title: string;
  data: Array<{ label: string; value: number }>;
  accent?: string;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <section className="rounded-lg border border-ink-700 bg-ink-850 p-5">
      <h3 className="font-display text-lg text-paper">{title}</h3>
      <div className="mt-4 space-y-2.5">
        {data.map((d) => (
          <div key={d.label} className="grid grid-cols-[minmax(0,1fr)_2.5rem] items-center gap-2 sm:grid-cols-[9rem_1fr_2.5rem] sm:gap-3">
            <span className="truncate font-mono text-[11px] text-paper-dim sm:text-right order-1 sm:order-none col-span-2 sm:col-span-1">
              {d.label}
            </span>
            <div className="meter order-2 sm:order-none" title={`${d.label}: ${d.value}`}>
              <div
                style={{
                  width: `${(d.value / max) * 100}%`,
                  background: accent,
                }}
              />
            </div>
            <span className="order-3 font-mono text-[11px] text-paper sm:order-none">{d.value}</span>
          </div>
        ))}
        {data.length === 0 && (
          <p className="text-xs text-muted">No data yet.</p>
        )}
      </div>
    </section>
  );
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-ink-700 bg-ink-850 p-4" title={hint}>
      <div className="font-mono text-2xl text-brass-300">{value}</div>
      <div className="mt-1 text-[11px] uppercase tracking-wider text-muted">{label}</div>
    </div>
  );
}

export default function Insights({ jobs, meta }: { jobs: Job[]; meta: Meta }) {
  const byCategory = Object.entries(meta.byCategory ?? {})
    .map(([k, v]) => ({
      label: CATEGORY_LABELS[k as keyof typeof CATEGORY_LABELS] ?? k,
      value: v,
    }))
    .sort((a, b) => b.value - a.value);

  const byCountry = Object.entries(meta.byCountry ?? {})
    .map(([k, v]) => ({ label: COUNTRY_NAMES[k] ?? k, value: v }))
    .sort((a, b) => b.value - a.value);

  const contract = meta.contractCount ?? 0;
  const refreshed = new Date(meta.lastRefresh);

  return (
    <div className="h-full overflow-y-auto graticule">
      <div className="mx-auto max-w-4xl px-6 py-8">
        <header className="rise mb-6">
          <h2 className="font-display text-3xl text-paper">Corpus insights</h2>
          <p className="mt-1 text-sm text-muted">
            What the discovery funnel is actually finding — refreshed{" "}
            {refreshed.toLocaleString(undefined, {
              month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
            })}
            .
          </p>
        </header>

        <div className="rise grid grid-cols-2 gap-3 sm:grid-cols-4" style={{ animationDelay: "60ms" }}>
          <Tile label="Jobs in scope" value={String(meta.total)} />
          <Tile
            label="Source-verified"
            value={`${meta.verifiedPct}%`}
            hint="Traced to the employer's own ATS / board / government listing"
          />
          <Tile label="Remote" value={String(meta.remoteCount ?? 0)} />
          <Tile
            label="Intl remote"
            value={String(meta.intlRemoteCount ?? 0)}
            hint="Remote roles at employers outside the US"
          />
          <Tile label="NE on-site" value={String(meta.newEnglandCount ?? 0)} />
          <Tile label="Contract gigs" value={String(contract)} />
          <Tile label="Avg worth" value={String(meta.avgWorth ?? "–")} />
          <Tile
            label="Queued now"
            value={String(jobs.filter((j) => j.applyStatus === "queued").length)}
          />
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div className="rise" style={{ animationDelay: "120ms" }}>
            <BarRows title="By lane" data={byCategory} />
          </div>
          <div className="rise" style={{ animationDelay: "180ms" }}>
            <BarRows
              title="By employer country"
              data={byCountry}
              accent="var(--color-lagoon-400)"
            />
          </div>
        </div>

        <p className="mt-6 text-xs leading-relaxed text-muted">
          Sources: employer ATS boards (verified by construction) · USAJOBS ·
          five remote job boards · capped Firecrawl web search. New England
          municipal/consultancy postings mostly live on aggregators — the
          Indeed sweep runs as a companion channel in Claude sessions, and
          on-site counts will grow as the daily search accumulates.
        </p>
      </div>
    </div>
  );
}
