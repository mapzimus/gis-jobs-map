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
  const avgWorth = jobs.length
    ? Math.round(jobs.reduce((s, j) => s + (j.worthScore ?? 0), 0) / jobs.length)
    : 0;
  const applied = jobs.filter((j) => j.applyStatus === "applied").length;
  const refreshed = new Date(meta.lastRefresh).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  const stats: [string, string][] = [
    ["Visible", `${visibleCount} / ${meta.total}`],
    ["Remote", `${meta.remoteCount ?? "—"}`],
    ["Applied", `${applied}`],
    ["Avg worth", `${avgWorth}`],
    ["Avg trust", `${avgTrust}`],
    ["Refreshed", refreshed],
  ];

  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
      {stats.map(([label, value]) => (
        <div key={label} className="flex items-baseline gap-1.5">
          <span className="text-stone-500">{label}</span>
          <span className="font-semibold text-stone-900">{value}</span>
        </div>
      ))}
    </div>
  );
}
