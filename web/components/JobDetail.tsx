import TrustBadge from "./TrustBadge";
import { locationLabel } from "./JobList";
import { CATEGORY_LABELS, type Job } from "@/lib/types";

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
}: {
  job: Job;
  onClose: () => void;
}) {
  const salary = salaryLabel(job);

  return (
    <div className="flex h-full flex-col overflow-y-auto bg-white p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-gray-900">{job.title}</h2>
          <p className="text-sm text-gray-600">
            {job.employer} · {locationLabel(job)}
          </p>
        </div>
        <button
          onClick={onClose}
          aria-label="Close job detail"
          className="rounded p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-700"
        >
          ✕
        </button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-gray-600">
        <TrustBadge score={job.trustScore} />
        <span className="rounded-full bg-gray-100 px-2 py-0.5">
          {CATEGORY_LABELS[job.category]}
        </span>
        {salary && (
          <span className="rounded-full bg-gray-100 px-2 py-0.5">{salary}</span>
        )}
        {job.postedDate && (
          <span className="rounded-full bg-gray-100 px-2 py-0.5">
            Posted {new Date(job.postedDate).toLocaleDateString()}
          </span>
        )}
      </div>

      {/* The whole point of the project: link to the REAL posting. */}
      <div className="mt-4">
        {job.canonicalUrl ? (
          <a
            href={job.canonicalUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block rounded bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            View original posting
            {job.atsVendor ? ` (${job.atsVendor})` : ""} ↗
          </a>
        ) : (
          <div className="rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800">
            <p className="font-semibold">No verified source found.</p>
            <p className="mt-1">
              This posting could not be traced to an employer site or ATS —
              treat with caution.{" "}
              <a
                href={job.sourceUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="underline"
              >
                View where it was discovered ↗
              </a>
            </p>
          </div>
        )}
      </div>

      <section className="mt-4">
        <h3 className="text-sm font-semibold text-gray-900">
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
            <li className="text-xs text-gray-500">
              Neutral — no signals either way.
            </li>
          )}
        </ul>
      </section>

      {job.description && (
        <section className="mt-4">
          <h3 className="text-sm font-semibold text-gray-900">Description</h3>
          <p className="mt-1 whitespace-pre-line text-sm text-gray-700">
            {job.description}
          </p>
        </section>
      )}

      <p className="mt-4 text-xs text-gray-400">
        First seen by our pipeline:{" "}
        {new Date(job.firstSeen).toLocaleDateString()}
      </p>
    </div>
  );
}
