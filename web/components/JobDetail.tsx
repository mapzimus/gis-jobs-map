import TrustBadge from "./TrustBadge";
import { locationLabel } from "./JobList";
import {
  APPLY_STATUS_LABELS,
  CATEGORY_LABELS,
  type ApplyStatus,
  type Job,
} from "@/lib/types";

function salaryLabel(job: Job): string | null {
  if (job.salaryMin === null && job.salaryMax === null) return null;
  const fmt = (n: number) => `$${n.toLocaleString()}`;
  if (job.salaryMin !== null && job.salaryMax !== null)
    return `${fmt(job.salaryMin)} – ${fmt(job.salaryMax)}`;
  return fmt((job.salaryMin ?? job.salaryMax)!);
}

export default function JobDetail({
  job,
  onClose,
  onStatus,
}: {
  job: Job;
  onClose: () => void;
  onStatus: (status: ApplyStatus, notes?: string) => void;
}) {
  const salary = salaryLabel(job);
  const status = job.applyStatus ?? "new";

  return (
    <div className="flex h-full flex-col overflow-y-auto bg-white p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-stone-900">{job.title}</h2>
          <p className="text-sm text-stone-600">
            {job.employer} · {locationLabel(job)}
          </p>
        </div>
        <button
          onClick={onClose}
          aria-label="Close job detail"
          className="rounded p-1 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
        >
          ✕
        </button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-stone-600">
        <span className="rounded bg-teal-50 px-2 py-0.5 font-semibold text-teal-900">
          Worth {job.worthScore ?? 0}
        </span>
        <TrustBadge score={job.trustScore} />
        <span className="rounded-full bg-stone-100 px-2 py-0.5">
          {CATEGORY_LABELS[job.category]}
        </span>
        <span className="rounded-full bg-stone-100 px-2 py-0.5">
          {APPLY_STATUS_LABELS[status]}
          {job.sprintDay ? ` · Day ${job.sprintDay}` : ""}
        </span>
        {salary && (
          <span className="rounded-full bg-stone-100 px-2 py-0.5">{salary}</span>
        )}
        {job.postedDate && (
          <span className="rounded-full bg-stone-100 px-2 py-0.5">
            Posted {new Date(job.postedDate).toLocaleDateString()}
          </span>
        )}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        {job.canonicalUrl ? (
          <a
            href={job.canonicalUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block rounded bg-teal-800 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-900"
          >
            Open posting
            {job.atsVendor ? ` (${job.atsVendor})` : ""} ↗
          </a>
        ) : (
          <a
            href={job.sourceUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block rounded border border-amber-400 bg-amber-50 px-4 py-2 text-sm font-semibold text-amber-900"
          >
            Unverified source ↗
          </a>
        )}
        <button
          onClick={() => onStatus("applied")}
          className="rounded bg-emerald-700 px-3 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
        >
          Mark applied
        </button>
        <button
          onClick={() => onStatus("queued")}
          className="rounded border border-sky-300 bg-sky-50 px-3 py-2 text-sm font-medium text-sky-900 hover:bg-sky-100"
        >
          Queue
        </button>
        <button
          onClick={() => onStatus("skipped")}
          className="rounded border border-stone-300 px-3 py-2 text-sm text-stone-700 hover:bg-stone-50"
        >
          Skip
        </button>
        <button
          onClick={() => onStatus("rejected")}
          className="rounded border border-stone-300 px-3 py-2 text-sm text-stone-500 hover:bg-stone-50"
        >
          Reject
        </button>
      </div>

      {!job.canonicalUrl && (
        <div className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800">
          <p className="font-semibold">No verified employer source.</p>
          <p className="mt-1">
            Treat with caution — prefer jobs traced to Greenhouse, Lever, Ashby,
            Workday, or USAJOBS.
          </p>
        </div>
      )}

      {(job.worthReasons?.length ?? 0) > 0 && (
        <section className="mt-4">
          <h3 className="text-sm font-semibold text-stone-900">
            Why this worth score?
          </h3>
          <ul className="mt-2 space-y-1">
            {job.worthReasons.map((r) => (
              <li
                key={r.code}
                className={`flex items-center justify-between rounded px-2 py-1 text-xs ${
                  r.polarity === "pos"
                    ? "bg-teal-50 text-teal-900"
                    : "bg-red-50 text-red-800"
                }`}
              >
                <span>{r.label}</span>
                <span className="font-mono font-semibold">
                  {r.weight > 0 ? `+${r.weight}` : r.weight}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mt-4">
        <h3 className="text-sm font-semibold text-stone-900">
          Why this trust score?
        </h3>
        <ul className="mt-2 space-y-1">
          {job.trustReasons.map((r) => (
            <li
              key={r.code}
              className={`flex items-center justify-between rounded px-2 py-1 text-xs ${
                r.polarity === "pos"
                  ? "bg-green-50 text-green-800"
                  : "bg-red-50 text-red-800"
              }`}
            >
              <span>{r.label}</span>
              <span className="font-mono font-semibold">
                {r.weight > 0 ? `+${r.weight}` : r.weight}
              </span>
            </li>
          ))}
          {job.trustReasons.length === 0 && (
            <li className="text-xs text-stone-500">
              Neutral — no signals either way.
            </li>
          )}
        </ul>
      </section>

      {job.description && (
        <section className="mt-4">
          <h3 className="text-sm font-semibold text-stone-900">Description</h3>
          <p className="mt-1 whitespace-pre-line text-sm text-stone-700">
            {job.description.slice(0, 2500)}
            {job.description.length > 2500 ? "…" : ""}
          </p>
        </section>
      )}

      <p className="mt-4 text-xs text-stone-400">
        First seen: {new Date(job.firstSeen).toLocaleDateString()}
        {job.notes ? ` · Notes: ${job.notes}` : ""}
      </p>
    </div>
  );
}
