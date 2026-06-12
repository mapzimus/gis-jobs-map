"use client";

import { useEffect, useMemo, useState } from "react";

import FilterSidebar from "@/components/FilterSidebar";
import JobDetail from "@/components/JobDetail";
import JobList from "@/components/JobList";
import MapView from "@/components/MapView";
import StateChoropleth from "@/components/StateChoropleth";
import StatsBar from "@/components/StatsBar";
import { loadData } from "@/lib/data";
import { applyFilters, DEFAULT_FILTERS, type Filters } from "@/lib/filters";
import type { Job, Meta } from "@/lib/types";

type View = "state" | "map";

export default function Home() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [view, setView] = useState<View>("state");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    loadData()
      .then(({ jobs, meta }) => {
        setJobs(jobs);
        setMeta(meta);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const filtered = useMemo(
    () => (jobs ? applyFilters(jobs, filters) : []),
    [jobs, filters],
  );

  // Choropleth counts respect every filter EXCEPT the state filter itself,
  // so clicking a state doesn't blank out the rest of the map.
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

  const selectedJob = filtered.find((j) => j.id === selectedId) ?? null;

  if (error) {
    return (
      <main className="flex min-h-screen items-center justify-center p-8">
        <div className="max-w-md rounded border border-amber-300 bg-amber-50 p-6 text-sm text-amber-900">
          <h1 className="font-bold">No job data yet</h1>
          <p className="mt-2">{error}</p>
          <pre className="mt-3 rounded bg-amber-100 p-2 text-xs">
            cd pipeline && uv run gisjobs refresh
          </pre>
        </div>
      </main>
    );
  }

  if (!jobs || !meta) {
    return (
      <main className="flex min-h-screen items-center justify-center text-gray-400">
        Loading jobs…
      </main>
    );
  }

  return (
    <div className="flex h-screen flex-col">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-gray-200 bg-white px-4 py-3">
        <h1 className="text-lg font-bold text-gray-900">
          🗺️ GIS Jobs Atlas
        </h1>
        <StatsBar meta={meta} jobs={filtered} visibleCount={filtered.length} />
        <div className="ml-auto flex rounded-lg border border-gray-300 p-0.5 text-sm">
          {(
            [
              ["state", "By State"],
              ["map", "Map"],
            ] as [View, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setView(key)}
              className={`rounded-md px-3 py-1 ${
                view === key
                  ? "bg-blue-600 font-semibold text-white"
                  : "text-gray-600 hover:bg-gray-100"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <aside className="w-60 shrink-0 overflow-y-auto border-r border-gray-200 bg-white p-4">
          <FilterSidebar
            filters={filters}
            onChange={setFilters}
            availableStates={availableStates}
          />
        </aside>

        <main className="min-w-0 flex-1 bg-gray-50">
          {view === "state" ? (
            <StateChoropleth
              counts={stateCounts}
              selectedState={filters.state}
              onSelectState={(usps) => setFilters({ ...filters, state: usps })}
            />
          ) : (
            <MapView jobs={filtered} onSelect={setSelectedId} />
          )}
        </main>

        <aside className="flex w-96 shrink-0 flex-col border-l border-gray-200 bg-white">
          {selectedJob ? (
            <JobDetail job={selectedJob} onClose={() => setSelectedId(null)} />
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
