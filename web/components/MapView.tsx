"use client";

import maplibregl, {
  type GeoJSONSource,
  type MapMouseEvent,
  type StyleSpecification,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import type { FeatureCollection, Point } from "geojson";

import { TRUST_COLORS } from "@/lib/filters";
import type { Job } from "@/lib/types";

// Token-free basemap (Carto Positron — light, lets the pins carry the color).
const STYLE_URL = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";
const USA_CENTER: [number, number] = [-98.5, 39.5];

// Used when the basemap CDN can't be reached (offline, firewall, CDN outage).
// The job pins are the point of this view; the basemap is context, so losing
// it should cost the tiles, not the whole map.
const FALLBACK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#e8edf3" } },
  ],
};

// A blocked CDN often doesn't fail — the request just hangs, and maplibre
// fires no "error" event. Without this deadline the map stays a blank
// rectangle indefinitely with nothing logged.
const BASEMAP_TIMEOUT_MS = 8000;

function toGeoJSON(jobs: Job[]): FeatureCollection<Point> {
  return {
    type: "FeatureCollection",
    features: jobs
      .filter((j) => j.lat !== null && j.lng !== null)
      .map((j) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [j.lng!, j.lat!] },
        properties: { id: j.id, trust: j.trustScore, title: j.title },
      })),
  };
}

export default function MapView({
  jobs,
  onSelect,
}: {
  jobs: Job[];
  onSelect: (id: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapLoaded, setMapLoaded] = useState(false);
  const [basemapFailed, setBasemapFailed] = useState(false);
  const onSelectRef = useRef(onSelect);
  // Swapping styles rebuilds every source, so re-seeding needs the current
  // jobs — read from a ref rather than the effect's captured value.
  const jobsRef = useRef(jobs);

  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    jobsRef.current = jobs;
  }, [jobs]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: STYLE_URL,
      center: USA_CENTER,
      zoom: 3.4,
      attributionControl: { compact: true },
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }));

    // Fires for the initial style AND for the fallback swap. setStyle discards
    // all sources and layers, so they are added here rather than on "load"
    // (which only fires once) to survive the swap.
    map.on("style.load", () => {
      map.addSource("jobs", {
        type: "geojson",
        // starts empty; the sync effect below fills it once mapLoaded flips
        data: { type: "FeatureCollection", features: [] },
        cluster: true,
        clusterMaxZoom: 10,
        clusterRadius: 45,
      });

      map.addLayer({
        id: "clusters",
        type: "circle",
        source: "jobs",
        filter: ["has", "point_count"],
        paint: {
          "circle-color": "#2563eb",
          "circle-opacity": 0.85,
          "circle-radius": ["step", ["get", "point_count"], 14, 10, 18, 30, 24],
          "circle-stroke-width": 2,
          "circle-stroke-color": "#fff",
        },
      });
      // A symbol layer needs a glyphs endpoint to render text, and the offline
      // fallback style has none. Adding it anyway fails and aborts the rest of
      // this handler — taking the job pins with it. Cluster circles without
      // their counts are a far better degradation than no pins at all.
      if (map.getStyle()?.glyphs) {
        map.addLayer({
          id: "cluster-count",
          type: "symbol",
          source: "jobs",
          filter: ["has", "point_count"],
          layout: {
            "text-field": ["get", "point_count_abbreviated"],
            "text-size": 12,
          },
          paint: { "text-color": "#fff" },
        });
      }
      map.addLayer({
        id: "job-points",
        type: "circle",
        source: "jobs",
        filter: ["!", ["has", "point_count"]],
        paint: {
          "circle-color": [
            "step",
            ["get", "trust"],
            TRUST_COLORS.low,
            40,
            TRUST_COLORS.mid,
            70,
            TRUST_COLORS.high,
          ],
          "circle-radius": 7,
          "circle-stroke-width": 1.5,
          "circle-stroke-color": "#fff",
        },
      });

      // Re-seed from the ref so a fallback swap keeps the pins it had.
      (map.getSource("jobs") as GeoJSONSource | undefined)?.setData(
        toGeoJSON(jobsRef.current),
      );

      setMapLoaded(true);
    });

    // Layer-scoped handlers live on the map, not the layer, so registering
    // them once outside "style.load" avoids stacking duplicates per swap.
    map.on("click", "clusters", async (e: MapMouseEvent) => {
      const [cluster] = map.queryRenderedFeatures(e.point, { layers: ["clusters"] });
      const source = map.getSource("jobs") as GeoJSONSource;
      const zoom = await source.getClusterExpansionZoom(
        cluster.properties.cluster_id as number,
      );
      map.easeTo({
        center: (cluster.geometry as Point).coordinates as [number, number],
        zoom,
      });
    });
    map.on("click", "job-points", (e: MapMouseEvent) => {
      const [point] = map.queryRenderedFeatures(e.point, { layers: ["job-points"] });
      if (point) onSelectRef.current(point.properties.id as string);
    });
    for (const layer of ["clusters", "job-points"]) {
      map.on("mouseenter", layer, () => (map.getCanvas().style.cursor = "pointer"));
      map.on("mouseleave", layer, () => (map.getCanvas().style.cursor = ""));
    }

    // --- Basemap failure handling -------------------------------------------
    let settled = false;
    const applyFallbackBasemap = () => {
      if (settled) return;
      settled = true;
      setBasemapFailed(true);
      map.setStyle(FALLBACK_STYLE); // triggers "style.load" -> layers re-added
    };

    map.on("error", () => {
      // Style errors arrive before the style is usable; ignore later noise
      // (a single missing tile shouldn't blank a working basemap).
      if (!map.isStyleLoaded()) applyFallbackBasemap();
    });

    // The hang case: no error ever arrives, so fall back on a deadline.
    const timer = setTimeout(() => {
      if (!map.isStyleLoaded()) applyFallbackBasemap();
    }, BASEMAP_TIMEOUT_MS);

    map.once("style.load", () => {
      settled = true; // real basemap made it; stop watching
      clearTimeout(timer);
    });

    return () => {
      clearTimeout(timer);
      map.remove();
      mapRef.current = null;
      setMapLoaded(false);
    };
  }, []);

  // Keep pins in sync with the filtered job list.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapLoaded) return;
    (map.getSource("jobs") as GeoJSONSource | undefined)?.setData(toGeoJSON(jobs));
  }, [jobs, mapLoaded]);

  // Frame the actual jobs once they're known.
  //
  // The static USA_CENTER/zoom 3.4 default assumes a full-width map. This one
  // shares the row with a sidebar and the job list, leaving it ~776px wide —
  // about 52 degrees of longitude, so the view ends near -72.7 and every New
  // England pin sits off the right edge. On a New England job hunt the default
  // view couldn't show a single located job.
  //
  // Only fires once, so filtering or panning afterwards doesn't yank the map
  // out from under you.
  const hasFitRef = useRef(false);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapLoaded || hasFitRef.current) return;
    const located = jobs.filter((j) => j.lat !== null && j.lng !== null);
    if (located.length === 0) return; // all-remote: keep the USA overview
    const bounds = new maplibregl.LngLatBounds();
    for (const j of located) bounds.extend([j.lng!, j.lat!]);
    map.fitBounds(bounds, { padding: 72, maxZoom: 9, duration: 0 });
    hasFitRef.current = true;
  }, [jobs, mapLoaded]);

  const remoteCount = jobs.filter((j) => j.remote && j.lat === null).length;

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      {basemapFailed && (
        <div className="absolute left-2 top-2 rounded bg-amber-50 px-3 py-1.5 text-xs text-amber-900 shadow ring-1 ring-amber-200">
          ⚠️ Basemap tiles couldn&apos;t load — job pins still work
        </div>
      )}
      {remoteCount > 0 && (
        <div className="absolute right-2 top-2 rounded bg-white/95 px-3 py-1.5 text-xs text-gray-700 shadow">
          🌐 <span className="font-semibold">{remoteCount}</span> remote job
          {remoteCount === 1 ? "" : "s"} not shown on the map — see the list
        </div>
      )}
    </div>
  );
}
