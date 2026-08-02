"use client";

import maplibregl, { type GeoJSONSource, type MapMouseEvent } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import type { FeatureCollection, Point } from "geojson";

import { TRUST_COLORS } from "@/lib/filters";
import type { Job } from "@/lib/types";

// Token-free basemap (Carto Positron — light, lets the pins carry the color).
const STYLE_URL = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";
const USA_CENTER: [number, number] = [-98.5, 39.5];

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
  const onSelectRef = useRef(onSelect);

  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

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

    map.on("load", () => {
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

      setMapLoaded(true);
    });

    return () => {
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

  const remoteCount = jobs.filter((j) => j.remote && j.lat === null).length;

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      {remoteCount > 0 && (
        <div className="absolute right-2 top-2 rounded bg-white/95 px-3 py-1.5 text-xs text-gray-700 shadow">
          🌐 <span className="font-semibold">{remoteCount}</span> remote job
          {remoteCount === 1 ? "" : "s"} not shown on the map — see the list
        </div>
      )}
    </div>
  );
}
