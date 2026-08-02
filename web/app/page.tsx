"use client";

import { useEffect, useMemo, useState } from "react";

import FilterSidebar from "@/components/FilterSidebar";
import JobDetail from "@/components/JobDetail";
import JobList from "@/components/JobList";
import MapView from "@/components/MapView";
import SprintBoard from "@/components/SprintBoard";
import StateChoropleth from "@/components/StateChoropleth";
import StatsBar from "@/components/StatsBar";
import { mergeLocalApplies, saveLocalApply } from "@/lib/applyLocal";
import { loadData } from "@/lib/data";
import { applyFilters, DEFAULT_FILTERS, type Filters } from "@/lib/filters";
import type { ApplyStatus, Job, Meta } from "@/lib/types";

type View = "sprint" | "state" | "map";

export default function Home() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [view, setView] = useState<View>("sprint");
  const [selectedId, setSelectedId] = useState<string | null>(null);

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

  const stateCounts = useMemo(() => {
    if (!jobs) return {};
    const counts: Record<string, number> = {};
    for (const job of applyFilters(jobs, { ...filters, state: null })) {
      if (job.state) counts[job.state] = (counts[job.state] ?? 0) + 1;
    }
    return counts;
  }, [jobs, filters]);

  const availableStates = useMemo(
    () => [...new Set((jobs ?? []).map((j) => j.state).filter((s): s is string => !!s))].sort(),
    [jobs],
  );

  const selectedJob = filtered.find((j) => j.id === selectedId)
    ?? jobs?.find((j) => j.id === selectedId)
    ?? null;

  const setStatus = (status: ApplyStatus) => {
    if (!selectedId || !jobs) return;
    saveLocalApply(selectedId, status);
    setJobs(
      jobs.map((j) =>
        j.id === selectedId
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
      <main className="flex min-h-screen items-center justify-center bg-stone-100 p-8">
        <div className="max-w-md rounded border border-amber-300 bg-amber-50 p-6 text-sm text-amber-900">
          <h1 className="font-bold">No job data yet</h1>
          <p className="mt-2">{error}</p>
          <pre className="mt-3 overflow-x-auto rounded bg-amber-100 p-2 text-xs">
{`cd pipeline
uv run gisjobs refresh --limit 200
uv run gisjobs sprint --days 7 --per-day 5`}
          </pre>
        </div>
      </main>
    );
  }

  if (!jobs || !meta) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-stone-100 text-stone-400">
        Loading jobs…
      </main>
    );
  }

  return (
    <div className="flex h-screen flex-col bg-stone-100">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-stone-200 bg-white px-4 py-3">
        <div>
          <p className="text-[10px] uppercase tracking-[0.22em] text-teal-800/80">
            Personal search client
          </p>
          <h1 className="font-serif text-xl leading-tight text-stone-900">
            GIS Jobs Atlas
          </h1>
        </div>
        <StatsBar meta={meta} jobs={jobs} visibleCount={filtered.length} />
        <div className="ml-auto flex rounded-lg border border-stone-300 p-0.5 text-sm">
          {(
            [
              ["sprint", "Sprint"],
              ["state", "By State"],
              ["map", "Map"],
            ] as [View, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setView(key)}
              className={`rounded-md px-3 py-1 ${
                view === key
                  ? "bg-teal-800 font-semibold text-white"
                  : "text-stone-600 hover:bg-stone-100"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <aside className="w-60 shrink-0 overflow-y-auto border-r border-stone-200 bg-white p-4">
          <FilterSidebar
            filters={filters}
            onChange={setFilters}
            availableStates={availableStates}
          />
        </aside>

        <main className="min-w-0 flex-1">
          {view === "sprint" ? (
            <SprintBoard
              jobs={jobs}
              selectedDay={filters.sprintDay}
              onSelectDay={(day) => setFilters({ ...filters, sprintDay: day })}
              onSelectJob={setSelectedId}
            />
          ) : view === "state" ? (
            <StateChoropleth
              counts={stateCounts}
              selectedState={filters.state}
              onSelectState={(usps) => setFilters({ ...filters, state: usps })}
            />
          ) : (
            <MapView jobs={filtered} onSelect={setSelectedId} />
          )}
        </main>

        <aside className="flex w-96 shrink-0 flex-col border-l border-stone-200 bg-white">
          {selectedJob ? (
            <JobDetail
              job={selectedJob}
              onClose={() => setSelectedId(null)}
              onStatus={setStatus}
            />
          ) : (
            <JobList
              jobs={filtered}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
          )}
        </aside>
      </div>
    </div>
  );
}
