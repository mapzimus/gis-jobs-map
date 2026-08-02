"use client";

import { useState } from "react";

import TrustBadge from "./TrustBadge";
import { APPLY_STATUS_LABELS, type ApplyStatus, type Job } from "@/lib/types";

type SortKey = "worth" | "trust" | "date";

export function locationLabel(job: Job): string {
  const place = [job.city, job.state].filter(Boolean).join(", ");
  if (job.remote) return place ? `Remote · ${place}` : "Remote";
  return place || "Location unknown";
}

function statusDot(status: ApplyStatus): string {
  switch (status) {
    case "applied":
      return "bg-emerald-500";
    case "queued":
      return "bg-sky-500";
    case "skipped":
    case "rejected":
      return "bg-stone-400";
    default:
      return "bg-amber-400";
  }
}

export default function JobList({
  jobs,
  selectedId,
  onSelect,
}: {
  jobs: Job[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const [sort, setSort] = useState<SortKey>("worth");

  const sorted = [...jobs].sort((a, b) => {
    if (sort === "worth") return (b.worthScore ?? 0) - (a.worthScore ?? 0);
    if (sort === "trust") return b.trustScore - a.trustScore;
    return (b.postedDate ?? b.firstSeen).localeCompare(a.postedDate ?? a.firstSeen);
  });

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-stone-200 px-3 py-2 text-xs">
        <span className="font-semibold text-stone-700">
          {jobs.length} job{jobs.length === 1 ? "" : "s"}
        </span>
        <div className="flex gap-1">
          {(["worth", "trust", "date"] as SortKey[]).map((key) => (
            <button
              key={key}
              onClick={() => setSort(key)}
              className={`rounded px-2 py-0.5 ${
                sort === key
                  ? "bg-teal-800 text-white"
                  : "text-stone-600 hover:bg-stone-100"
              }`}
            >
              {key === "worth" ? "Worth" : key === "trust" ? "Trust" : "Newest"}
            </button>
          ))}
        </div>
      </div>

      <ul className="flex-1 divide-y divide-stone-100 overflow-y-auto">
        {sorted.map((job) => (
          <li key={job.id}>
            <button
              onClick={() => onSelect(job.id)}
              className={`w-full px-3 py-2 text-left hover:bg-teal-50 ${
                job.id === selectedId ? "bg-teal-50" : ""
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="font-medium text-stone-900">{job.title}</span>
                <div className="flex shrink-0 items-center gap-1.5">
                  <span className="tabular-nums text-xs font-semibold text-teal-800">
                    W{job.worthScore ?? 0}
                  </span>
                  <TrustBadge score={job.trustScore} />
                </div>
              </div>
              <div className="mt-0.5 flex items-center gap-1.5 text-xs text-stone-500">
                <span
                  className={`inline-block h-1.5 w-1.5 rounded-full ${statusDot(job.applyStatus ?? "new")}`}
                  title={APPLY_STATUS_LABELS[job.applyStatus ?? "new"]}
                />
                {job.employer} · {locationLabel(job)}
                {job.sprintDay ? ` · Day ${job.sprintDay}` : ""}
              </div>
            </button>
          </li>
        ))}
        {sorted.length === 0 && (
          <li className="px-3 py-8 text-center text-sm text-stone-500">
            No jobs match the current filters.
          </li>
        )}
      </ul>
    </div>
  );
}
