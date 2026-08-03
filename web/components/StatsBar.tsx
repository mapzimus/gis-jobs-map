"use client";

import type { Job, Meta } from "@/lib/types";

function Stat({ value, label, tone }: { value: string | number; label: string; tone?: string }) {
  return (
    <div className="flex items-baseline gap-1.5">
      <span className={`font-mono text-sm ${tone ?? "text-brass-300"}`}>{value}</span>
      <span className="text-[10px] uppercase tracking-wider text-muted">{label}</span>
    </div>
  );
}

export default function StatsBar({
  meta,
  jobs,
  visibleCount,
}: {
  meta: Meta;
  jobs: Job[];
  visibleCount: number;
}) {
  const applied = jobs.filter((j) => j.applyStatus === "applied").length;
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
      <Stat value={visibleCount} label="in view" />
      <Stat value={meta.total} label="in scope" />
      <Stat value={`${meta.verifiedPct}%`} label="verified" tone="text-signal-green" />
      <Stat value={meta.remoteCount ?? 0} label="remote" tone="text-lagoon-300" />
      <Stat value={meta.intlRemoteCount ?? 0} label="intl" tone="text-lagoon-300" />
      <Stat value={meta.newEnglandCount ?? 0} label="NE on-site" />
      <Stat value={applied} label="applied" tone="text-signal-green" />
    </div>
  );
}
