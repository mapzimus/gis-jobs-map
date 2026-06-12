"use client";

import { useState } from "react";

import TrustBadge from "./TrustBadge";
import { CATEGORY_LABELS, type Job } from "@/lib/types";

type SortKey = "trust" | "date";

export function locationLabel(job: Job): string {
  const place = [job.city, job.state].filter(Boolean).join(", ");
  if (job.remote) return place ? `Remote · ${place}` : "Remote";
  return place || "Location unknown";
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
  const [sort, setSort] = useState<SortKey>("trust");

  const sorted = [...jobs].sort((a, b) =>
    sort === "trust"
      ? b.trustScore - a.trustScore
      : (b.postedDate ?? b.firstSeen).localeCompare(a.postedDate ?? a.firstSeen),
  );

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-gray-200 px-3 py-2 text-xs">
        <span className="font-semibold text-gray-700">
          {jobs.length} job{jobs.length === 1 ? "" : "s"}
        </span>
        <div className="flex gap-1">
          {(["trust", "date"] as SortKey[]).map((key) => (
            <button
              key={key}
              onClick={() => setSort(key)}
              className={`rounded px-2 py-0.5 ${
                sort === key
                  ? "bg-blue-600 text-white"
                  : "text-gray-600 hover:bg-gray-100"
              }`}
            >
              {key === "trust" ? "Trust" : "Newest"}
            </button>
          ))}
        </div>
      </div>

      <ul className="flex-1 divide-y divide-gray-100 overflow-y-auto">
        {sorted.map((job) => (
          <li key={job.id}>
            <button
              onClick={() => onSelect(job.id)}
              className={`w-full px-3 py-2 text-left hover:bg-blue-50 ${
                job.id === selectedId ? "bg-blue-50" : ""
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="font-medium text-gray-900">{job.title}</span>
                <TrustBadge score={job.trustScore} />
              </div>
              <div className="mt-0.5 text-xs text-gray-500">
                {job.employer} · {locationLabel(job)} ·{" "}
                {CATEGORY_LABELS[job.category]}
              </div>
            </button>
          </li>
        ))}
        {sorted.length === 0 && (
          <li className="px-3 py-8 text-center text-sm text-gray-500">
            No jobs match the current filters.
          </li>
        )}
      </ul>
    </div>
  );
}
