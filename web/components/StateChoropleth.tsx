"use client";

import { geoAlbersUsa, geoPath } from "d3-geo";
import { scaleQuantize } from "d3-scale";
import { useEffect, useMemo, useState } from "react";
import { feature } from "topojson-client";
import type { Feature, Geometry } from "geojson";
import type { Topology, GeometryCollection } from "topojson-specification";

import { asset } from "@/lib/basePath";
import { FIPS_TO_USPS, STATE_NAMES } from "@/lib/states";

// us-atlas 3.x TopoJSON is UNprojected (lon/lat) — project with Albers USA,
// which tucks AK/HI into the standard 975x610 frame.
const VIEW_W = 975;
const VIEW_H = 610;
const BLUES = ["#dbeafe", "#bfdbfe", "#93c5fd", "#60a5fa", "#3b82f6", "#1d4ed8"];

type StateFeature = Feature<Geometry, { name: string }>;

let statesCache: StateFeature[] | null = null;

export default function StateChoropleth({
  counts,
  selectedState,
  onSelectState,
}: {
  counts: Record<string, number>;
  selectedState: string | null;
  onSelectState: (usps: string | null) => void;
}) {
  const [states, setStates] = useState<StateFeature[] | null>(statesCache);
  const [hover, setHover] = useState<{ usps: string; x: number; y: number } | null>(null);

  useEffect(() => {
    if (statesCache) return;
    fetch(asset("/data/states-10m.json"))
      .then((r) => r.json())
      .then((topo: Topology<{ states: GeometryCollection<{ name: string }> }>) => {
        statesCache = feature(topo, topo.objects.states).features;
        setStates(statesCache);
      });
  }, []);

  const path = useMemo(
    () => geoPath(geoAlbersUsa().scale(1300).translate([VIEW_W / 2, VIEW_H / 2])),
    [],
  );
  const maxCount = Math.max(1, ...Object.values(counts));
  const color = scaleQuantize<string>().domain([1, maxCount + 1]).range(BLUES);

  if (!states) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-gray-400">
        Loading map…
      </div>
    );
  }

  return (
    <div className="relative h-full w-full">
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        className="h-full w-full"
        role="img"
        aria-label="US map of job counts by state"
      >
        {states.map((f) => {
          const usps = FIPS_TO_USPS[String(f.id).padStart(2, "0")];
          if (!usps) return null;
          const count = counts[usps] ?? 0;
          const isSelected = usps === selectedState;
          return (
            <path
              key={usps}
              d={path(f) ?? undefined}
              fill={count > 0 ? color(count) : "#f3f4f6"}
              stroke={isSelected ? "#111827" : "#fff"}
              strokeWidth={isSelected ? 2 : 0.75}
              className="cursor-pointer transition-opacity hover:opacity-80"
              onClick={() => onSelectState(isSelected ? null : usps)}
              onMouseMove={(e) => {
                const rect = e.currentTarget.ownerSVGElement!.getBoundingClientRect();
                setHover({ usps, x: e.clientX - rect.left, y: e.clientY - rect.top });
              }}
              onMouseLeave={() => setHover(null)}
            />
          );
        })}
      </svg>

      {hover && (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded bg-gray-900 px-2 py-1 text-xs text-white shadow"
          style={{ left: hover.x, top: hover.y - 8 }}
        >
          {STATE_NAMES[hover.usps]}: {counts[hover.usps] ?? 0} job
          {(counts[hover.usps] ?? 0) === 1 ? "" : "s"}
        </div>
      )}

      <div className="absolute bottom-2 left-2 flex items-center gap-1 rounded bg-white/90 px-2 py-1 text-xs text-gray-600 shadow">
        <span>1</span>
        {BLUES.map((c) => (
          <span key={c} className="h-3 w-4" style={{ backgroundColor: c }} />
        ))}
        <span>{maxCount}</span>
        <span className="ml-2 text-gray-400">click a state to filter</span>
      </div>
    </div>
  );
}
