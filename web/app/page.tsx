"use client";

import { useEffect, useMemo, useState } from "react";

import FilterSidebar from "@/components/FilterSidebar";
import Insights from "@/components/Insights";
import JobDetail from "@/components/JobDetail";
import JobList from "@/components/JobList";
import MapView from "@/components/MapView";
import QueueBoard from "@/components/QueueBoard";
import StatsBar from "@/components/StatsBar";
import { mergeLocalApplies, saveLocalApply } from "@/lib/applyLocal";
import { loadData } from "@/lib/data";
import { applyFilters, DEFAULT_FILTERS, type Filters } from "@/lib/filters";
import type { ApplyStatus, Job, Meta } from "@/lib/types";

type View = "globe" | "queue" | "browse" | "insights";

const VIEWS: Array<[View, string]> = [
  ["globe", "Globe"],
  ["queue", "Queue"],
  ["browse", "Browse"],
  ["insights", "Insights"],
];

export default function Home() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [view, setView] = useState<View>("globe");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);

  useEffect(() => {
    loadData()
      .then(({ jobs, meta }) => {
        setJobs(mergeLocalApplies(jobs));
        setMeta(meta);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const filtered = useMemo(
    () => (jobs ? applyFilters(jobs, filters) : []),
    [jobs, filters],
  );

  const availableStates = useMemo(
    () =>
      [...new Set((jobs ?? []).map((j) => j.state).filter((s): s is string => !!s))].sort(),
    [jobs],
  );
  const availableCountries = useMemo(
    () =>
      [...new Set((jobs ?? []).map((j) => j.country).filter((c): c is string => !!c))].sort(),
    [jobs],
  );

  const selectedJob =
    filtered.find((j) => j.id === selectedId) ??
    jobs?.find((j) => j.id === selectedId) ??
    null;

  const setStatusFor = (id: string, status: ApplyStatus) => {
    if (!jobs) return;
    saveLocalApply(id, status);
    setJobs(
      jobs.map((j) =>
        j.id === id
          ? {
              ...j,
              applyStatus: status,
              appliedAt: status === "applied" ? new Date().toISOString() : j.appliedAt,
            }
          : j,
      ),
    );
  };

  if (error) {
    return (
      <main className="flex min-h-dvh items-center justify-center p-8">
        <div className="max-w-md rounded-lg border border-signal-amber/40 bg-ink-850 p-6 text-sm">
          <h1 className="font-display text-lg text-paper">No job data yet</h1>
          <p className="mt-2 text-paper-dim">{error}</p>
          <pre className="mt-3 overflow-x-auto rounded bg-ink-900 p-3 font-mono text-xs text-brass-300">
{`cd pipeline
uv run gisjobs refresh --limit 200
uv run gisjobs queue`}
          </pre>
        </div>
      </main>
    );
  }

  if (!jobs || !meta) {
    return (
      <main className="flex min-h-dvh items-center justify-center font-mono text-sm text-muted">
        surveying…
      </main>
    );
  }

  const showSidebar = view === "browse" || view === "globe";
  const showListPanel = view === "browse";
  const closeDetail = () => setSelectedId(null);

  const filterPanel = (
    <FilterSidebar
      filters={filters}
      onChange={setFilters}
      availableStates={availableStates}
      availableCountries={availableCountries}
    />
  );

  const detailOrList = selectedJob ? (
    <JobDetail
      job={selectedJob}
      onClose={closeDetail}
      onStatus={(s) => setStatusFor(selectedJob.id, s)}
    />
  ) : (
    <JobList jobs={filtered} selectedId={selectedId} onSelect={setSelectedId} />
  );

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-ink-700 bg-ink-900 px-3 py-2.5 sm:gap-x-6 sm:px-5 sm:py-3">
        <div className="flex min-w-0 items-baseline gap-2 sm:gap-3">
          <h1 className="font-display text-lg tracking-tight text-paper sm:text-xl">
            GIS Jobs <span className="text-brass-400">Atlas</span>
          </h1>
          <span className="hidden font-mono text-[10px] uppercase tracking-[0.2em] text-muted sm:block">
            NE on-site + remote worldwide
          </span>
        </div>

        {/* Mobile: one compact stat; desktop: full bar */}
        <div className="flex items-center gap-3 sm:hidden">
          <span className="font-mono text-sm text-brass-300">{filtered.length}</span>
          <span className="text-[10px] uppercase tracking-wider text-muted">in view</span>
        </div>
        <div className="hidden sm:block">
          <StatsBar meta={meta} jobs={jobs} visibleCount={filtered.length} />
        </div>

        <div className="ml-auto flex items-center gap-2">
          {showSidebar && (
            <button
              type="button"
              onClick={() => setFiltersOpen(true)}
              className="inline-flex min-h-10 cursor-pointer items-center rounded-md border border-ink-600 px-3 py-2 font-mono text-xs text-paper-dim hover:bg-ink-700 lg:hidden"
            >
              Filters
            </button>
          )}
          <nav className="flex rounded-md border border-ink-600 p-0.5 font-mono text-xs">
            {VIEWS.map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => {
                  setView(key);
                  setFiltersOpen(false); // close the mobile drawer on view switch
                }}
                className={`min-h-10 cursor-pointer rounded px-2.5 py-2 sm:px-3 ${
                  view === key
                    ? "bg-brass-400 font-semibold text-ink-950"
                    : "text-paper-dim hover:bg-ink-700"
                }`}
              >
                {label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* Desktop filter rail */}
        {showSidebar && (
          <aside className="hidden w-64 shrink-0 overflow-y-auto border-r border-ink-700 bg-ink-900 p-4 lg:block">
            {filterPanel}
          </aside>
        )}

        <main className="min-w-0 flex-1 bg-ink-950">
          {view === "globe" && <MapView jobs={filtered} onSelect={setSelectedId} />}
          {view === "queue" && (
            <QueueBoard
              jobs={filtered}
              selectedId={selectedId}
              onSelect={setSelectedId}
              onStatus={setStatusFor}
            />
          )}
          {view === "browse" && (
            <div className="h-full graticule">
              <JobListPane
                jobs={filtered}
                selectedId={selectedId}
                onSelect={setSelectedId}
              />
            </div>
          )}
          {view === "insights" && <Insights jobs={jobs} meta={meta} />}
        </main>

        {/* Desktop detail / browse list rail */}
        {(selectedJob || showListPanel) && (
          <aside className="hidden w-96 shrink-0 flex-col border-l border-ink-700 bg-ink-900 lg:flex">
            {detailOrList}
          </aside>
        )}

        {/* Mobile filter drawer */}
        {filtersOpen && (
          <div className="absolute inset-0 z-40 flex lg:hidden">
            <button
              type="button"
              aria-label="Close filters"
              className="absolute inset-0 bg-ink-950/70"
              onClick={() => setFiltersOpen(false)}
            />
            <aside className="relative z-10 flex h-full w-full max-w-sm flex-col border-r border-ink-700 bg-ink-900 shadow-xl">
              <div className="flex items-center justify-between border-b border-ink-700 px-4 py-3">
                <span className="font-mono text-xs uppercase tracking-wider text-muted">
                  Filters
                </span>
                <button
                  type="button"
                  onClick={() => setFiltersOpen(false)}
                  className="min-h-10 cursor-pointer rounded border border-ink-600 px-3 py-2 font-mono text-xs text-paper-dim hover:text-paper"
                >
                  done
                </button>
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto p-4">{filterPanel}</div>
            </aside>
          </div>
        )}

        {/* Mobile job detail overlay (full screen) */}
        {selectedJob && (
          <div className="absolute inset-0 z-30 flex flex-col bg-ink-900 lg:hidden">
            {detailOrList}
          </div>
        )}
      </div>
    </div>
  );
}

function JobListPane({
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
    <div className="h-full overflow-y-auto px-4 py-4 sm:px-6 sm:py-6">
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {sorted.map((job, i) => (
          <button
            key={job.id}
            type="button"
            onClick={() => onSelect(job.id)}
            className={`rise min-h-16 cursor-pointer rounded-lg border bg-ink-850 p-4 text-left transition-colors ${
              selectedId === job.id
                ? "border-brass-400/70"
                : "border-ink-700 hover:border-ink-400"
            }`}
            style={{ animationDelay: `${Math.min(i, 12) * 35}ms` }}
          >
            <div className="flex items-baseline justify-between gap-2">
              <span className="truncate text-sm font-medium text-paper">{job.title}</span>
              <span className="shrink-0 font-mono text-sm text-brass-300">
                {job.worthScore}
              </span>
            </div>
            <div className="mt-1 truncate text-xs text-muted">{job.employer}</div>
            <div className="mt-2 font-mono text-[10px] text-paper-dim">
              {job.remote
                ? `remote${job.country && job.country !== "US" ? ` · ${job.country}` : ""}`
                : [job.city, job.state].filter(Boolean).join(", ") || "—"}
              {" · trust "}
              {job.trustScore}
            </div>
          </button>
        ))}
      </div>
      {sorted.length === 0 && (
        <p className="mt-16 text-center text-sm text-muted">
          Nothing matches these filters.
        </p>
      )}
    </div>
  );
}
