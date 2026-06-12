import { TRUST_COLORS, trustTier } from "@/lib/filters";

export default function TrustBadge({ score }: { score: number }) {
  return (
    <span
      className="inline-flex min-w-9 items-center justify-center rounded-full px-2 py-0.5 text-xs font-bold text-white tabular-nums"
      style={{ backgroundColor: TRUST_COLORS[trustTier(score)] }}
      title={`Trust score ${score}/100`}
    >
      {score}
    </span>
  );
}
