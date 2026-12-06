import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Layers, ShieldAlert } from "lucide-react";
import {
  HAZARD_CLASSES,
  HAZARD_COLOR_MAP,
  type GeoJsonFeature,
  type GeoJsonFeatureCollection,
} from "../../entities/mission/types";

const LEMBAH_ANAI_CENTER: [number, number] = [100.3419, -0.4782];

function buildOfflineMapStyle(isDark: boolean): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      "offline-grid": {
        type: "geojson",
        data: buildSumbarReferenceGrid(),
      },
    },
    layers: [
      {
        id: "offline-background",
        type: "background",
        paint: {
          "background-color": isDark ? "#0D1726" : "#E2E8F0",
        },
      },
      {
        id: "offline-grid-lines",
        type: "line",
        source: "offline-grid",
        paint: {
          "line-color": isDark ? "#1E293B" : "#CBD5E1",
          "line-width": 1,
        },
      },
    ],
  };
}

function buildSumbarReferenceGrid(): GeoJSON.FeatureCollection {
  const features: GeoJSON.Feature[] = [];
  for (let lon = 100.28; lon <= 100.44; lon += 0.005) {
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [lon, -0.55],
          [lon, -0.42],
        ],
      },
    });
  }
  for (let lat = -0.55; lat <= -0.42; lat += 0.005) {
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [100.28, lat],
          [100.44, lat],
        ],
      },
    });
  }
  return { type: "FeatureCollection", features };
}

interface OfflineHazardMapProps {
  geojson: GeoJsonFeatureCollection | null;
  selectedPolyId: string | null;
  visibleClasses: Record<string, boolean>;
  isDark: boolean;
  onToggleClass: (classKey: string) => void;
  onSelectFeature: (feature: GeoJsonFeature) => void;
}

export function OfflineHazardMap({
  geojson,
  selectedPolyId,
  visibleClasses,
  isDark,
  onToggleClass,
  onSelectFeature,
}: OfflineHazardMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  const filteredFeatures =
    geojson?.features.filter((f) => visibleClasses[f.properties.hazard_class] !== false) ?? [];

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Graceful guard for headless / non-WebGL test environments
    try {
      const testCanvas = document.createElement("canvas");
      const gl =
        testCanvas.getContext("webgl2") ||
        testCanvas.getContext("webgl") ||
        testCanvas.getContext("experimental-webgl");
      if (!gl) {
        setWebglUnavailable(true);
        return;
      }
    } catch {
      setWebglUnavailable(true);
      return;
    }

    const map = new maplibregl.Map({
      container,
      style: buildOfflineMapStyle(isDark),
      center: LEMBAH_ANAI_CENTER,
      zoom: 15.5,
      attributionControl: false,
    });

    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-left");

    map.on("load", () => {
      map.addSource("hazards", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "hazards-fill",
        type: "fill",
        source: "hazards",
        paint: {
          "fill-color": [
            "match",
            ["get", "hazard_class"],
            "flood_galodo",
            HAZARD_COLOR_MAP.flood_galodo,
            "landslide_scar",
            HAZARD_COLOR_MAP.landslide_scar,
            "debris_blocked_road",
            HAZARD_COLOR_MAP.debris_blocked_road,
            "affected_structure",
            HAZARD_COLOR_MAP.affected_structure,
            "normal_water",
            HAZARD_COLOR_MAP.normal_water,
            "#64748B",
          ],
          "fill-opacity": 0.52,
        },
      });

      map.addLayer({
        id: "hazards-outline",
        type: "line",
        source: "hazards",
        paint: {
          "line-color": [
            "case",
            ["==", ["get", "intersects_road"], true],
            "#9333EA",
            "#FFFFFF",
          ],
          "line-width": ["case", ["==", ["get", "intersects_road"], true], 2.5, 1.4],
        },
      });

      map.on("click", "hazards-fill", (ev) => {
        const clicked = ev.features?.[0];
        if (!clicked || !geojson) return;
        const polyId = String(clicked.properties?.poly_id ?? clicked.id ?? "");
        const matched = geojson.features.find((f) => f.id === polyId);
        if (matched) {
          onSelectFeature(matched);
        }
      });

      map.on("mouseenter", "hazards-fill", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "hazards-fill", () => {
        map.getCanvas().style.cursor = "";
      });
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [isDark]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const updateSource = () => {
      const source = map.getSource("hazards") as maplibregl.GeoJSONSource | undefined;
      if (!source) return;
      source.setData({
        type: "FeatureCollection",
        features: filteredFeatures.map((f) => ({
          type: "Feature" as const,
          id: f.id,
          geometry: f.geometry,
          properties: {
            ...f.properties,
            poly_id: f.id,
            is_selected: f.id === selectedPolyId,
          },
        })),
      });

      if (filteredFeatures.length > 0) {
        const firstCoord = filteredFeatures[0].geometry.coordinates[0]?.[0];
        if (firstCoord && firstCoord.length >= 2) {
          map.easeTo({ center: [firstCoord[0], firstCoord[1]], zoom: 16.5, duration: 500 });
        }
      }
    };

    if (map.isStyleLoaded()) {
      updateSource();
    } else {
      map.once("load", updateSource);
    }
  }, [filteredFeatures, selectedPolyId]);

  return (
    <section
      aria-label="Kanvas Peta Kebencanaan Offline"
      className="relative h-[46vh] w-full overflow-hidden border-b border-slate-300 bg-slate-200 dark:border-posko-border dark:bg-posko-bg lg:h-full lg:border-b-0 lg:border-r"
    >
      {webglUnavailable ? (
        <div
          data-testid="offline-map-fallback"
          className="flex h-full w-full flex-col items-center justify-center p-6 text-center"
        >
          <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
            Kanvas Peta Offline Sumatera Barat (Koridor Lembah Anai)
          </p>
          <p className="mt-1 text-xs tabular-nums text-slate-500 dark:text-slate-400">
            {filteredFeatures.length} poligon bahaya aktif (UTM 47S → WGS84)
          </p>
        </div>
      ) : (
        <div ref={containerRef} className="h-full w-full" />
      )}

      {/* Disclaimer badge */}
      <div className="pointer-events-none absolute left-3 top-3 z-10 flex items-center gap-1.5 rounded-md border border-amber-500/40 bg-slate-950/85 px-2.5 py-1.5 text-xs font-medium text-amber-200 backdrop-blur-sm">
        <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
        <span>{geojson?.metadata.disclaimer ?? "Indikasi AI — Memerlukan Verifikasi Operator"}</span>
      </div>

      {/* Floating Layer Controls */}
      <aside
        aria-label="Kontrol Layer Kelas Bahaya"
        className="panel-elevation absolute bottom-3 right-3 z-10 max-w-[230px] rounded-lg border border-slate-300 bg-white/95 p-3 text-xs dark:border-posko-border dark:bg-posko-surface/95"
      >
        <div className="mb-2 flex items-center gap-1.5 font-semibold text-slate-800 dark:text-slate-200">
          <Layers className="h-3.5 w-3.5 text-tealaction dark:text-teal-400" aria-hidden="true" />
          <span>Layer Kelas Galodo</span>
        </div>
        <div className="space-y-1.5">
          {HAZARD_CLASSES.map((cls) => (
            <label
              key={cls.key}
              className="flex cursor-pointer items-center gap-2 text-slate-700 dark:text-slate-300"
            >
              <input
                type="checkbox"
                checked={visibleClasses[cls.key] !== false}
                onChange={() => onToggleClass(cls.key)}
                className="h-3.5 w-3.5 rounded border-slate-400 accent-teal-700"
              />
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-sm"
                style={{ backgroundColor: cls.color }}
                aria-hidden="true"
              />
              <span className="truncate">{cls.shortLabel}</span>
            </label>
          ))}
        </div>
      </aside>
    </section>
  );
}
