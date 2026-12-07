import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Protocol } from "pmtiles";
import { ChevronDown, ChevronUp, Layers, LocateFixed, ShieldAlert } from "lucide-react";
import {
  HAZARD_CLASSES,
  HAZARD_COLOR_MAP,
  type BasemapInfo,
  type GeoJsonFeature,
  type GeoJsonFeatureCollection,
  type KeyframeItem,
} from "../../entities/mission/types";

const LEMBAH_ANAI_CENTER: [number, number] = [100.3419, -0.4782];
const EMPTY_FC: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

const ACTIVE_HAZARD_FILTERS = HAZARD_CLASSES.filter((c) => c.key !== "normal_water");

let pmtilesProtocolRegistered = false;
function ensurePmtilesProtocol(): void {
  if (pmtilesProtocolRegistered) return;
  try {
    const protocol = new Protocol();
    maplibregl.addProtocol("pmtiles", protocol.tile);
    pmtilesProtocolRegistered = true;
  } catch {
    // Safe fallback if protocol already registered in hot-reload
  }
}

function buildSumbarReferenceGrid(): GeoJSON.FeatureCollection {
  const features: GeoJSON.Feature[] = [];
  for (let lon = 100.28; lon <= 100.44; lon += 0.002) {
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [Number(lon.toFixed(4)), -0.55],
          [Number(lon.toFixed(4)), -0.42],
        ],
      },
    });
  }
  for (let lat = -0.55; lat <= -0.42; lat += 0.002) {
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [100.28, Number(lat.toFixed(4))],
          [100.44, Number(lat.toFixed(4))],
        ],
      },
    });
  }
  return { type: "FeatureCollection", features };
}

type BasemapMode = "offline" | "street" | "satellite";

function buildMapStyle(
  isDark: boolean,
  pmtilesUrl: string | null,
  basemapMode: BasemapMode,
  corridorBbox: number[]
): maplibregl.StyleSpecification {
  const [minLon, minLat, maxLon, maxLat] =
    corridorBbox.length === 4 ? corridorBbox : [100.28, -0.55, 100.44, -0.42];

  const sources: maplibregl.StyleSpecification["sources"] = {
    "offline-demnas": {
      type: "image",
      url: "/api/v1/gis/demnas-hillshade.png",
      coordinates: [
        [minLon, maxLat],
        [maxLon, maxLat],
        [maxLon, minLat],
        [minLon, minLat],
      ],
    },
    "offline-grid": {
      type: "geojson",
      data: buildSumbarReferenceGrid(),
    },
  };

  const layers: maplibregl.LayerSpecification[] = [
    {
      id: "offline-background",
      type: "background",
      paint: {
        "background-color": isDark ? "#0D1726" : "#E8EEF5",
      },
    },
    {
      id: "offline-demnas-layer",
      type: "raster",
      source: "offline-demnas",
      paint: {
        "raster-opacity": isDark ? 0.88 : 0.76,
        "raster-fade-duration": 0,
      },
    },
    {
      id: "offline-grid-lines",
      type: "line",
      source: "offline-grid",
      paint: {
        "line-color": isDark ? "rgba(148, 163, 184, 0.12)" : "rgba(71, 85, 105, 0.14)",
        "line-width": 0.75,
      },
    },
  ];

  if (basemapMode === "street") {
    sources["online-street"] = {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      maxzoom: 19,
      attribution: "Tiles © Esri — World Street Map",
    };
    layers.push({
      id: "online-street-layer",
      type: "raster",
      source: "online-street",
      paint: {
        "raster-opacity": isDark ? 0.85 : 0.96,
      },
    });
  } else if (basemapMode === "satellite") {
    sources["online-satellite"] = {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      maxzoom: 19,
      attribution: "Tiles © Esri — World Imagery",
    };
    layers.push({
      id: "online-satellite-layer",
      type: "raster",
      source: "online-satellite",
      paint: {
        "raster-opacity": 0.95,
      },
    });
  }

  if (pmtilesUrl && basemapMode === "offline") {
    const absUrl = `${window.location.origin}${pmtilesUrl}`;
    sources["sumbar-pmtiles"] = {
      type: "vector",
      url: `pmtiles://${absUrl}`,
    };
    layers.push(
      {
        id: "pmtiles-water",
        type: "fill",
        source: "sumbar-pmtiles",
        "source-layer": "water",
        paint: { "fill-color": isDark ? "#0C2D48" : "#93C5FD", "fill-opacity": 0.65 },
      },
      {
        id: "pmtiles-buildings",
        type: "fill",
        source: "sumbar-pmtiles",
        "source-layer": "buildings",
        paint: {
          "fill-color": isDark ? "#1E293B" : "#CBD5E1",
          "fill-outline-color": isDark ? "#334155" : "#94A3B8",
          "fill-opacity": 0.72,
        },
      },
      {
        id: "pmtiles-roads",
        type: "line",
        source: "sumbar-pmtiles",
        "source-layer": "roads",
        paint: { "line-color": isDark ? "#475569" : "#64748B", "line-width": 1.4 },
      }
    );
  }

  return { version: 8, sources, layers };
}

function buildFlightPathGeoJson(keyframes: KeyframeItem[]): GeoJSON.FeatureCollection {
  if (keyframes.length === 0) return EMPTY_FC;
  const features: GeoJSON.Feature[] = [];
  if (keyframes.length >= 2) {
    features.push({
      type: "Feature",
      properties: { kind: "track" },
      geometry: {
        type: "LineString",
        coordinates: keyframes.map((kf) => [kf.lon, kf.lat]),
      },
    });
  }
  for (const kf of keyframes) {
    features.push({
      type: "Feature",
      properties: { kind: "waypoint", frame_id: kf.frame_id, alt_agl: kf.alt_agl },
      geometry: {
        type: "Point",
        coordinates: [kf.lon, kf.lat],
      },
    });
  }
  return { type: "FeatureCollection", features };
}

function computeGeoJsonBounds(
  features: GeoJsonFeature[],
  keyframes: KeyframeItem[]
): maplibregl.LngLatBoundsLike | null {
  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;

  for (const f of features) {
    for (const ring of f.geometry.coordinates) {
      for (const [lon, lat] of ring) {
        if (lon < minLon) minLon = lon;
        if (lon > maxLon) maxLon = lon;
        if (lat < minLat) minLat = lat;
        if (lat > maxLat) maxLat = lat;
      }
    }
  }
  for (const kf of keyframes) {
    if (kf.lon < minLon) minLon = kf.lon;
    if (kf.lon > maxLon) maxLon = kf.lon;
    if (kf.lat < minLat) minLat = kf.lat;
    if (kf.lat > maxLat) maxLat = kf.lat;
  }

  if (!Number.isFinite(minLon) || !Number.isFinite(minLat)) return null;
  if (maxLon - minLon < 0.0006) {
    minLon -= 0.0003;
    maxLon += 0.0003;
  }
  if (maxLat - minLat < 0.0006) {
    minLat -= 0.0003;
    maxLat += 0.0003;
  }
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ];
}

function computeFeatureCenter(feature: GeoJsonFeature): [number, number] | null {
  const ring = feature.geometry.coordinates?.[0];
  if (!ring || ring.length === 0) return null;
  let sumLon = 0;
  let sumLat = 0;
  for (const [lon, lat] of ring) {
    sumLon += lon;
    sumLat += lat;
  }
  return [sumLon / ring.length, sumLat / ring.length];
}

interface OfflineHazardMapProps {
  geojson: GeoJsonFeatureCollection | null;
  keyframes?: KeyframeItem[];
  roadsGeoJson?: GeoJSON.FeatureCollection | null;
  basemapInfo?: BasemapInfo | null;
  selectedPolyId: string | null;
  visibleClasses: Record<string, boolean>;
  isDark: boolean;
  onToggleClass: (classKey: string) => void;
  onSelectFeature: (feature: GeoJsonFeature) => void;
}

export function OfflineHazardMap({
  geojson,
  keyframes = [],
  roadsGeoJson = null,
  basemapInfo = null,
  selectedPolyId,
  visibleClasses,
  isDark,
  onToggleClass,
  onSelectFeature,
}: OfflineHazardMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const geojsonRef = useRef<GeoJsonFeatureCollection | null>(geojson);
  const roadsRef = useRef<GeoJSON.FeatureCollection | null>(roadsGeoJson);
  const keyframesRef = useRef<KeyframeItem[]>(keyframes);
  const selectedPolyIdRef = useRef<string | null>(selectedPolyId);
  const visibleClassesRef = useRef<Record<string, boolean>>(visibleClasses);
  const onSelectRef = useRef(onSelectFeature);
  const lastFittedMissionIdRef = useRef<string | null>(null);
  const lastClickSelectedIdRef = useRef<string | null>(null);

  const [webglUnavailable, setWebglUnavailable] = useState(false);
  const [basemapMode, setBasemapMode] = useState<BasemapMode>("offline");
  const [legendExpanded, setLegendExpanded] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 : true
  );
  const [hoverInfo, setHoverInfo] = useState<string | null>(null);

  geojsonRef.current = geojson;
  roadsRef.current = roadsGeoJson;
  keyframesRef.current = keyframes;
  selectedPolyIdRef.current = selectedPolyId;
  visibleClassesRef.current = visibleClasses;
  onSelectRef.current = onSelectFeature;

  const filteredFeatures = useMemo(
    () =>
      geojson?.features.filter((f) => visibleClasses[f.properties.hazard_class] !== false) ?? [],
    [geojson, visibleClasses]
  );

  const pmtilesUrl = basemapInfo?.pmtiles_available ? basemapInfo.pmtiles_url : null;
  const corridorBbox = basemapInfo?.corridor_bbox ?? [100.28, -0.55, 100.44, -0.42];
  const bboxKey = corridorBbox.join(",");

  const ensureOverlayLayers = useCallback(
    (map: maplibregl.Map, darkMode: boolean) => {
      if (!map.getSource("offline-corridor")) {
        map.addSource("offline-corridor", {
          type: "geojson",
          data: roadsRef.current ?? EMPTY_FC,
        });
      }
      if (!map.getLayer("corridor-waterways")) {
        map.addLayer({
          id: "corridor-waterways",
          type: "line",
          source: "offline-corridor",
          filter: ["has", "waterway"],
          paint: {
            "line-color": darkMode ? "#0EA5E9" : "#0284C7",
            "line-width": ["match", ["get", "waterway"], "river", 3.8, 2.0],
            "line-opacity": 0.72,
          },
        });
      }
      if (!map.getLayer("corridor-roads-casing")) {
        map.addLayer({
          id: "corridor-roads-casing",
          type: "line",
          source: "offline-corridor",
          filter: ["has", "highway"],
          paint: {
            "line-color": darkMode ? "#0F172A" : "#334155",
            "line-width": ["match", ["get", "highway"], "primary", 6.5, "trunk", 6.5, "secondary", 4.5, 2.8],
          },
        });
      }
      if (!map.getLayer("corridor-roads-line")) {
        map.addLayer({
          id: "corridor-roads-line",
          type: "line",
          source: "offline-corridor",
          filter: ["has", "highway"],
          paint: {
            "line-color": [
              "match",
              ["get", "highway"],
              ["primary", "trunk"],
              darkMode ? "#F59E0B" : "#D97706",
              "secondary",
              darkMode ? "#CBD5E1" : "#64748B",
              darkMode ? "#64748B" : "#94A3B8",
            ],
            "line-width": ["match", ["get", "highway"], "primary", 4.0, "trunk", 4.0, "secondary", 2.6, 1.6],
          },
        });
      }

      if (!map.getSource("flight-path")) {
        map.addSource("flight-path", {
          type: "geojson",
          data: buildFlightPathGeoJson(keyframesRef.current),
        });
      }
      if (!map.getLayer("flight-track-line")) {
        map.addLayer({
          id: "flight-track-line",
          type: "line",
          source: "flight-path",
          filter: ["==", ["get", "kind"], "track"],
          paint: {
            "line-color": "#14B8A6",
            "line-width": 2.2,
            "line-dasharray": [3, 2],
          },
        });
      }
      if (!map.getLayer("flight-waypoints")) {
        map.addLayer({
          id: "flight-waypoints",
          type: "circle",
          source: "flight-path",
          filter: ["==", ["get", "kind"], "waypoint"],
          paint: {
            "circle-radius": 4.5,
            "circle-color": "#14B8A6",
            "circle-stroke-width": 1.5,
            "circle-stroke-color": darkMode ? "#0B1220" : "#FFFFFF",
          },
        });
      }

      const activeGeo = geojsonRef.current;
      const activeVis = visibleClassesRef.current;
      const activeFeatures =
        activeGeo?.features.filter((f) => activeVis[f.properties.hazard_class] !== false) ?? [];

      if (!map.getSource("hazards")) {
        map.addSource("hazards", {
          type: "geojson",
          data: {
            type: "FeatureCollection",
            features: activeFeatures.map((f) => ({
              type: "Feature" as const,
              id: f.id,
              geometry: f.geometry,
              properties: {
                ...f.properties,
                poly_id: f.id,
                is_selected: f.id === selectedPolyIdRef.current,
              },
            })),
          },
        });
      }
      if (!map.getLayer("hazards-fill")) {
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
            "fill-opacity": ["case", ["==", ["get", "is_selected"], true], 0.8, 0.52],
          },
        });
      }
      if (!map.getLayer("hazards-outline")) {
        map.addLayer({
          id: "hazards-outline",
          type: "line",
          source: "hazards",
          paint: {
            "line-color": [
              "case",
              ["==", ["get", "is_selected"], true],
              "#38BDF8",
              ["==", ["get", "intersects_road"], true],
              "#C084FC",
              "#FFFFFF",
            ],
            "line-width": [
              "case",
              ["==", ["get", "is_selected"], true],
              3.5,
              ["==", ["get", "intersects_road"], true],
              2.2,
              1.2,
            ],
          },
        });
      }
    },
    []
  );

  // Initialize MapLibre instance ONCE per container/bbox (no flicker on theme/basemap switch)
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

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

    if (pmtilesUrl) {
      ensurePmtilesProtocol();
    }

    const map = new maplibregl.Map({
      container,
      style: buildMapStyle(isDark, pmtilesUrl, basemapMode, corridorBbox),
      center: LEMBAH_ANAI_CENTER,
      zoom: 16,
      attributionControl: false,
    });

    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-left");

    map.on("load", () => {
      ensureOverlayLayers(map, isDark);
    });

    map.on("click", "hazards-fill", (ev) => {
      const clicked = ev.features?.[0];
      const currentGeo = geojsonRef.current;
      if (!clicked || !currentGeo) return;
      const polyId = String(clicked.properties?.poly_id ?? clicked.id ?? "");
      const matched = currentGeo.features.find((f) => f.id === polyId);
      if (matched) {
        lastClickSelectedIdRef.current = matched.id;
        onSelectRef.current(matched);
      }
    });

    map.on("mousemove", "hazards-fill", (ev) => {
      map.getCanvas().style.cursor = "pointer";
      const props = ev.features?.[0]?.properties;
      if (props) {
        const clsLabel =
          HAZARD_CLASSES.find((c) => c.key === props.hazard_class)?.shortLabel ??
          String(props.hazard_class);
        const area = Number(props.area_m2 ?? 0).toLocaleString("id-ID", { maximumFractionDigits: 1 });
        const road = props.road_name ? ` · ${props.road_name}` : "";
        setHoverInfo(`${clsLabel} (${area} m²)${road}`);
      }
    });
    map.on("mouseleave", "hazards-fill", () => {
      map.getCanvas().style.cursor = "";
      setHoverInfo(null);
    });

    map.on("mousemove", "corridor-roads-line", (ev) => {
      const name = ev.features?.[0]?.properties?.name;
      if (name) setHoverInfo(`Ruas Jalan: ${String(name)}`);
    });
    map.on("mouseleave", "corridor-roads-line", () => {
      setHoverInfo(null);
    });

    map.on("mousemove", "corridor-waterways", (ev) => {
      const name = ev.features?.[0]?.properties?.name;
      if (name) setHoverInfo(`Alur Sungai: ${String(name)}`);
    });
    map.on("mouseleave", "corridor-waterways", () => {
      setHoverInfo(null);
    });

    mapRef.current = map;
    lastFittedMissionIdRef.current = null;
    return () => {
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bboxKey]);

  // Smoothly swap basemap/theme style WITHOUT resetting zoom/pan or destroying MapLibre
  const firstStyleRenderRef = useRef(true);
  useEffect(() => {
    if (firstStyleRenderRef.current) {
      firstStyleRenderRef.current = false;
      return;
    }
    const map = mapRef.current;
    if (!map) return;

    if (pmtilesUrl) {
      ensurePmtilesProtocol();
    }
    const nextStyle = buildMapStyle(isDark, pmtilesUrl, basemapMode, corridorBbox);
    map.once("style.load", () => {
      ensureOverlayLayers(map, isDark);
    });
    map.setStyle(nextStyle);
  }, [isDark, basemapMode, pmtilesUrl, corridorBbox, ensureOverlayLayers]);

  // Sync offline OSM corridor roads & waterways
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !roadsGeoJson) return;
    const applyRoads = () => {
      const src = map.getSource("offline-corridor") as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(roadsGeoJson);
    };
    if (map.isStyleLoaded()) applyRoads();
    else map.once("styledata", applyRoads);
  }, [roadsGeoJson]);

  // Sync drone flight track & keyframe waypoints
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const flightData = buildFlightPathGeoJson(keyframes);
    const applyFlight = () => {
      const src = map.getSource("flight-path") as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(flightData);
    };
    if (map.isStyleLoaded()) applyFlight();
    else map.once("styledata", applyFlight);
  }, [keyframes]);

  // Sync hazard polygons & auto-fit bounds ONLY when mission changes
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

      const currentMissionId = geojson?.metadata.mission_id ?? null;
      if (currentMissionId && lastFittedMissionIdRef.current !== currentMissionId) {
        const bounds = computeGeoJsonBounds(filteredFeatures, keyframes);
        if (bounds) {
          map.fitBounds(bounds, { padding: 56, maxZoom: 17.5, duration: 450 });
          lastFittedMissionIdRef.current = currentMissionId;
        }
      }
    };

    if (map.isStyleLoaded()) {
      updateSource();
    } else {
      map.once("styledata", updateSource);
    }
  }, [filteredFeatures, selectedPolyId, geojson?.metadata.mission_id, keyframes]);

  const handleRecenterToMission = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    const bounds = computeGeoJsonBounds(filteredFeatures, keyframes);
    if (bounds) {
      map.fitBounds(bounds, { padding: 56, maxZoom: 17.5, duration: 450 });
    } else {
      map.flyTo({ center: LEMBAH_ANAI_CENTER, zoom: 16, duration: 450 });
    }
  }, [filteredFeatures, keyframes]);

  // Smoothly flyTo selected polygon when user clicks an item in the right-hand list
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedPolyId || !geojson) return;
    if (lastClickSelectedIdRef.current === selectedPolyId) {
      lastClickSelectedIdRef.current = null;
      return;
    }
    const feat = geojson.features.find((f) => f.id === selectedPolyId);
    if (!feat) return;
    const center = computeFeatureCenter(feat);
    if (center) {
      map.flyTo({
        center,
        zoom: Math.max(map.getZoom(), 17),
        duration: 450,
      });
    }
  }, [selectedPolyId, geojson]);

  return (
    <section
      aria-label="Kanvas Peta Kebencanaan Offline"
      className="relative h-[44vh] w-full overflow-hidden border-b border-slate-300 bg-slate-200 dark:border-posko-border dark:bg-posko-bg lg:h-full lg:border-b-0 lg:border-r"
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
            {filteredFeatures.length} zona bahaya aktif · {keyframes.length} titik drone (UTM 47S → WGS84)
          </p>
        </div>
      ) : (
        <div ref={containerRef} className="h-full w-full" />
      )}

      {/* Disclaimer & Interactive Basemap Switcher */}
      <div className="absolute left-3 top-3 z-10 flex max-w-[calc(100%-4.5rem)] flex-col gap-1.5">
        <div className="pointer-events-none flex items-center gap-1.5 rounded-md border border-amber-500/40 bg-slate-950/90 px-2.5 py-1.5 text-xs font-medium text-amber-200 backdrop-blur-sm">
          <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
          <span className="truncate">
            {geojson?.metadata.disclaimer ?? "Indikasi AI — Memerlukan Verifikasi Operator"}
          </span>
        </div>
        <div
          role="group"
          aria-label="Pilih Peta Dasar MapLibre"
          className="inline-flex w-fit items-center gap-1 rounded-md border border-slate-700/80 bg-slate-950/90 p-1 text-[11px] backdrop-blur-sm"
        >
          {(
            [
              { id: "offline", label: "Offline Topo" },
              { id: "street", label: "Peta Jalan" },
              { id: "satellite", label: "Satelit" },
            ] as const
          ).map((mode) => (
            <button
              key={mode.id}
              type="button"
              onClick={() => setBasemapMode(mode.id)}
              className={`rounded px-2 py-1 font-medium transition ${
                basemapMode === mode.id
                  ? "bg-tealaction text-white"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`}
            >
              {mode.label}
            </button>
          ))}
          <button
            type="button"
            onClick={handleRecenterToMission}
            title="Fokus kembali ke lokasi poligon misi"
            aria-label="Fokus ke lokasi misi"
            className="ml-0.5 inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-medium text-teal-300 hover:bg-slate-800"
          >
            <LocateFixed className="h-3 w-3" aria-hidden="true" />
            <span>Fokus Misi</span>
          </button>
        </div>
      </div>

      {/* Live Hover Inspection Pill (Road/River/Zone name without cluttering canvas) */}
      {hoverInfo ? (
        <div className="pointer-events-none absolute bottom-10 left-3 z-10 max-w-[280px] truncate rounded-md border border-slate-600/80 bg-slate-950/90 px-2.5 py-1 text-[11px] font-medium text-slate-100 backdrop-blur-sm">
          {hoverInfo}
        </div>
      ) : null}

      {/* Floating Collapsible Layer & Map Reference Legend */}
      <aside
        aria-label="Kontrol Layer Kelas Bahaya"
        className="panel-elevation absolute bottom-3 right-3 z-10 w-[224px] rounded-lg border border-slate-300 bg-white/95 text-xs dark:border-posko-border dark:bg-posko-surface/95"
      >
        <button
          type="button"
          onClick={() => setLegendExpanded((prev) => !prev)}
          aria-expanded={legendExpanded}
          className="flex w-full items-center justify-between gap-2 px-3 py-2 font-semibold text-slate-800 dark:text-slate-200"
        >
          <span className="inline-flex items-center gap-1.5">
            <Layers className="h-3.5 w-3.5 text-tealaction dark:text-teal-400" aria-hidden="true" />
            <span>Legenda & Filter Peta</span>
          </span>
          {legendExpanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
          ) : (
            <ChevronUp className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
          )}
        </button>

        {legendExpanded ? (
          <div className="border-t border-slate-200 px-3 pb-2.5 pt-2 dark:border-posko-border">
            <div className="space-y-1">
              {ACTIVE_HAZARD_FILTERS.map((cls) => (
                <label
                  key={cls.key}
                  className="flex min-h-[28px] cursor-pointer items-center gap-2 rounded px-1 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/60"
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

            <div className="mt-2 border-t border-slate-200 pt-2 text-[11px] text-slate-600 dark:border-posko-border dark:text-slate-400">
              <div className="flex items-center gap-2 py-0.5">
                <span className="inline-block h-1 w-4 rounded bg-amber-500" aria-hidden="true" />
                <span>Jalan Utama / Nasional</span>
              </div>
              <div className="flex items-center gap-2 py-0.5">
                <span className="inline-block h-1 w-4 rounded bg-sky-500" aria-hidden="true" />
                <span>Sungai / Alur Air</span>
              </div>
              <div className="flex items-center gap-2 py-0.5">
                <span
                  className="inline-block w-4 border-t-2 border-dashed border-teal-400"
                  aria-hidden="true"
                />
                <span>Jalur Terbang Drone</span>
              </div>
            </div>
          </div>
        ) : null}
      </aside>
    </section>
  );
}
