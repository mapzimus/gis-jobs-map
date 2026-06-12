import type { Job, Meta } from "@/lib/types";

export default function StatsBar({
  meta,
  jobs,
  visibleCount,
}: {
  meta: Meta;
  jobs: Job[];
  visibleCount: number;
}) {
  const avgTrust = jobs.length
    ? Math.round(jobs.reduce((s, j) => s + j.trustScore, 0) / jobs.length)
    : 0;
  const refreshed = new Date(meta.lastRefresh).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  const stats: [string, string][] = [
    ["Jobs", `${visibleCount} / ${meta.total}`],
    ["Verified source", `${meta.verifiedPct}%`],
    ["Avg trust", `${avgTrust}`],
    ["Refreshed", refreshed],
  ];

  return (
    <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
      {stats.map(([label, value]) => (
        <div key={label} className="flex items-baseline gap-1.5">
          <span className="text-gray-500">{label}</span>
          <span className="font-semibold text-gray-900">{value}</span>
        </div>
      ))}
    </div>
  );
}
