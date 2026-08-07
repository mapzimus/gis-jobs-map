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

// Token-free dark basemap (Carto Dark Matter — matches the ops-room panel and
// makes the brass/trust pins glow).
const STYLE_URL = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
const ATLANTIC_CENTER: [number, number] = [-40, 32];

// Used when the basemap CDN can't be reached (offline, firewall, CDN outage).
// The job pins are the point of this view; the basemap is context, so losing
// it should cost the tiles, not the whole map. On the globe projection the
// background paints the sphere itself, so give it an ocean tone that reads
// as a planet against the page's near-black.
const FALLBACK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#12203c" } },
  ],
};

// A blocked basemap CDN often doesn't fail — the request just hangs, and
// maplibre fires no "error" event. Without this deadline the map stays a
// blank rectangle indefinitely with nothing logged.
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
      center: ATLANTIC_CENTER,
      zoom: 1.6,
      attributionControl: { compact: true },
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }));

    // Fires for the initial style AND for the fallback swap. setStyle discards
    // all sources and layers, so they are added here rather than on "load"
    // (which only fires once) to survive the swap.
    map.on("style.load", () => {
      // THE GLOBE. Projection is style-state, so it must be re-asserted after
      // every style (re)load — including the offline fallback, where the
      // background layer paints the sphere itself.
      map.setProjection({ type: "globe" });

      map.addSource("jobs", {
        type: "geojson",
        // starts empty; the sync effect below fills it once mapLoaded flips
        data: { type: "FeatureCollection", features: [] },
        // Light clustering only — NE posts are dense around Boston; a large
        // clusterRadius merges dozens of distinct city pins into one teal blob
        // that looks "standardized". Uncluster by zoom ~5 (state view).
        cluster: true,
        clusterMaxZoom: 5,
        clusterRadius: 28,
      });

      map.addLayer({
        id: "clusters",
        type: "circle",
        source: "jobs",
        filter: ["has", "point_count"],
        paint: {
          "circle-color": "#3ba99c",
          "circle-opacity": 0.9,
          "circle-radius": ["step", ["get", "point_count"], 14, 10, 18, 30, 24],
          "circle-stroke-width": 2,
          "circle-stroke-color": "#0b1120",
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
          paint: { "text-color": "#0b1120" },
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
          "circle-radius": 8,
          "circle-stroke-width": 1.5,
          "circle-stroke-color": "#0b1120",
          "circle-opacity": 0.92,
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

    // --- Idle rotation ------------------------------------------------------
    // The globe earns its keep by moving: a slow drift until the user touches
    // it (or prefers reduced motion), then it never auto-moves again.
    let rotating = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    const spin = () => {
      if (!rotating) return;
      const center = map.getCenter();
      center.lng += 0.02;
      map.jumpTo({ center });
      raf = requestAnimationFrame(spin);
    };
    const stopRotation = () => {
      rotating = false;
      cancelAnimationFrame(raf);
    };
    map.on("load", () => {
      if (rotating) raf = requestAnimationFrame(spin);
    });
    for (const ev of ["pointerdown", "wheel", "touchstart"] as const) {
      map.getCanvas().addEventListener(ev, stopRotation, { once: true, passive: true });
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
      stopRotation();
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

  // MapLibre needs an explicit resize when the flex container changes size
  // (mobile detail overlay open/close, filter drawer, orientation).
  useEffect(() => {
    const map = mapRef.current;
    const el = containerRef.current;
    if (!map || !el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => {
      map.resize();
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [mapLoaded]);

  const pinned = jobs.filter((j) => j.lat !== null && j.lng !== null).length;
  const unpinned = jobs.length - pinned;

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      <div className="pointer-events-none absolute left-3 top-3 max-w-[min(100%-1.5rem,18rem)] rounded border border-ink-600 bg-ink-900/85 px-3 py-2 font-mono text-[11px] text-paper-dim backdrop-blur">
        <span className="text-brass-300">{pinned}</span> pinned
        {unpinned > 0 && (
          <>
            {" · "}
            <span className="text-lagoon-300">{unpinned}</span>
            <span className="hidden sm:inline"> remote, location open — see Browse</span>
            <span className="sm:hidden"> open</span>
          </>
        )}
      </div>
      {basemapFailed && (
        <div className="absolute bottom-3 left-3 rounded border border-signal-amber/40 bg-ink-900/90 px-3 py-1.5 text-xs text-signal-amber">
          Basemap tiles couldn&apos;t load — pins still work
        </div>
      )}
    </div>
  );
}
