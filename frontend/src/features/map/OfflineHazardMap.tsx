import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { ChevronDown, ChevronUp, Layers, LocateFixed, ShieldAlert } from "lucide-react";
import {
  HAZARD_CLASSES,
  HAZARD_COLOR_MAP,
  type BasemapInfo,
  type GeoJsonFeature,
  type GeoJsonFeatureCollection,
  type KeyframeItem,
} from "../../entities/mission/types";
import {
  buildFlightPathGeoJson,
  buildMapStyle,
  computeFeatureCenter,
  computeGeoJsonBounds,
  DEFAULT_CORRIDOR_BBOX,
  EMPTY_FC,
  ensurePmtilesProtocol,
  LEMBAH_ANAI_CENTER,
  SUMBAR_HAZARD_REGIONS,
  SUMBAR_OFFLINE_LABELS,
  type BasemapMode,
} from "./mapConfig";

interface OfflineHazardMapProps {
  geojson: GeoJsonFeatureCollection | null;
  keyframes?: KeyframeItem[];
  roadsGeoJson?: GeoJSON.FeatureCollection | null;
  basemapInfo?: BasemapInfo | null;
  selectedPolyId: string | null;
  selectedFrameId?: string | null;
  visibleClasses: Record<string, boolean>;
  isDark: boolean;
  isEditingGeometry?: boolean;
  onToggleClass: (classKey: string) => void;
  onSelectFeature: (feature: GeoJsonFeature) => void;
  onSaveGeometry?: (polyId: string, coordinates: number[][][]) => Promise<void>;
  onCancelEditGeometry?: () => void;
}

export function OfflineHazardMap({
  geojson,
  keyframes = [],
  roadsGeoJson = null,
  basemapInfo = null,
  selectedPolyId,
  selectedFrameId = null,
  visibleClasses,
  isDark,
  isEditingGeometry = false,
  onToggleClass,
  onSelectFeature,
  onSaveGeometry,
  onCancelEditGeometry,
}: OfflineHazardMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const geojsonRef = useRef<GeoJsonFeatureCollection | null>(geojson);
  const roadsRef = useRef<GeoJSON.FeatureCollection | null>(roadsGeoJson);
  const keyframesRef = useRef<KeyframeItem[]>(keyframes);
  const selectedPolyIdRef = useRef<string | null>(selectedPolyId);
  const selectedFrameIdRef = useRef<string | null>(selectedFrameId);
  const visibleClassesRef = useRef<Record<string, boolean>>(visibleClasses);
  const onSelectRef = useRef(onSelectFeature);
  const lastFittedMissionIdRef = useRef<string | null>(null);
  const lastClickSelectedIdRef = useRef<string | null>(null);

  const [webglUnavailable, setWebglUnavailable] = useState(false);
  const [basemapMode, setBasemapMode] = useState<BasemapMode>("offline");
  const [showOsmOverlay, setShowOsmOverlay] = useState<boolean>(true);
  const [showFlightPath, setShowFlightPath] = useState<boolean>(true);
  const [isSavingGeometry, setIsSavingGeometry] = useState<boolean>(false);
  const [editRingVersion, setEditRingVersion] = useState<number>(0);
  const draftRingRef = useRef<number[][] | null>(null);
  const [legendExpanded, setLegendExpanded] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 : true
  );
  const [hoverInfo, setHoverInfo] = useState<string | null>(null);
  const [cursorCoords, setCursorCoords] = useState<{ lat: number; lon: number; zoom: number } | null>(
    null
  );
  const basemapModeRef = useRef<BasemapMode>(basemapMode);
  const showOsmOverlayRef = useRef<boolean>(showOsmOverlay);
  const showFlightPathRef = useRef<boolean>(showFlightPath);
  basemapModeRef.current = basemapMode;
  showOsmOverlayRef.current = showOsmOverlay;
  showFlightPathRef.current = showFlightPath;

  geojsonRef.current = geojson;
  roadsRef.current = roadsGeoJson;
  keyframesRef.current = keyframes;
  selectedPolyIdRef.current = selectedPolyId;
  selectedFrameIdRef.current = selectedFrameId;
  visibleClassesRef.current = visibleClasses;
  onSelectRef.current = onSelectFeature;

  const filteredFeatures = useMemo(
    () =>
      geojson?.features.filter((f) => visibleClasses[f.properties.hazard_class] !== false) ?? [],
    [geojson, visibleClasses]
  );

  const pmtilesUrl = basemapInfo?.pmtiles_available ? basemapInfo.pmtiles_url : null;
  const pmtilesUrlRef = useRef<string | null>(pmtilesUrl);
  pmtilesUrlRef.current = pmtilesUrl;
  const bboxKey = (basemapInfo?.corridor_bbox ?? DEFAULT_CORRIDOR_BBOX).join(",");
  const corridorBbox = useMemo(
    () => (basemapInfo?.corridor_bbox?.length === 4 ? basemapInfo.corridor_bbox : DEFAULT_CORRIDOR_BBOX),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [bboxKey]
  );

  const ensureOverlayLayers = useCallback(
    (map: maplibregl.Map, darkMode: boolean) => {
      const osmMinZoom =
        basemapModeRef.current === "offline" ? (pmtilesUrlRef.current ? 11 : 9) : 12;
      const osmVisibility = showOsmOverlayRef.current ? "visible" : "none";

      if (!map.getSource("offline-corridor")) {
        map.addSource("offline-corridor", {
          type: "geojson",
          data: roadsRef.current ?? EMPTY_FC,
          buffer: 32,
          tolerance: 0.5,
        });
      }
      if (!map.getLayer("corridor-waterways")) {
        map.addLayer({
          id: "corridor-waterways",
          type: "line",
          source: "offline-corridor",
          minzoom: osmMinZoom,
          filter: ["has", "waterway"],
          layout: { visibility: osmVisibility, "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": darkMode ? "#0EA5E9" : "#0284C7",
            "line-width": [
              "interpolate",
              ["linear"],
              ["zoom"],
              8,
              ["match", ["get", "waterway"], "river", 1.1, 0.5],
              12,
              ["match", ["get", "waterway"], "river", 2.4, 1.2],
              16,
              ["match", ["get", "waterway"], "river", 4.0, 2.0],
            ],
            "line-opacity": basemapModeRef.current === "offline" ? 0.78 : 0.65,
          },
        });
      }
      if (!map.getLayer("corridor-roads-casing")) {
        map.addLayer({
          id: "corridor-roads-casing",
          type: "line",
          source: "offline-corridor",
          minzoom: osmMinZoom,
          filter: ["has", "highway"],
          layout: { visibility: osmVisibility, "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": darkMode ? "#0F172A" : "#334155",
            "line-width": [
              "interpolate",
              ["linear"],
              ["zoom"],
              8,
              ["match", ["get", "highway"], ["motorway", "trunk", "primary"], 1.8, 0.8],
              12,
              [
                "match",
                ["get", "highway"],
                ["motorway", "motorway_link"],
                4.2,
                ["primary", "primary_link", "trunk", "trunk_link"],
                3.6,
                ["secondary", "secondary_link"],
                2.6,
                1.8,
              ],
              16,
              [
                "match",
                ["get", "highway"],
                ["motorway", "motorway_link"],
                7.2,
                ["primary", "primary_link", "trunk", "trunk_link"],
                6.2,
                ["secondary", "secondary_link"],
                4.6,
                ["tertiary", "tertiary_link"],
                3.6,
                2.6,
              ],
            ],
          },
        });
      }
      if (!map.getLayer("corridor-roads-line")) {
        map.addLayer({
          id: "corridor-roads-line",
          type: "line",
          source: "offline-corridor",
          minzoom: osmMinZoom,
          filter: ["has", "highway"],
          layout: { visibility: osmVisibility, "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": [
              "match",
              ["get", "highway"],
              ["motorway", "motorway_link"],
              darkMode ? "#FB923C" : "#EA580C",
              ["primary", "primary_link", "trunk", "trunk_link"],
              darkMode ? "#F59E0B" : "#D97706",
              ["secondary", "secondary_link", "tertiary", "tertiary_link"],
              darkMode ? "#CBD5E1" : "#64748B",
              darkMode ? "#64748B" : "#94A3B8",
            ],
            "line-width": [
              "interpolate",
              ["linear"],
              ["zoom"],
              8,
              ["match", ["get", "highway"], ["motorway", "trunk", "primary"], 1.1, 0.45],
              12,
              [
                "match",
                ["get", "highway"],
                ["motorway", "motorway_link"],
                2.8,
                ["primary", "primary_link", "trunk", "trunk_link"],
                2.3,
                ["secondary", "secondary_link"],
                1.6,
                1.0,
              ],
              16,
              [
                "match",
                ["get", "highway"],
                ["motorway", "motorway_link"],
                4.6,
                ["primary", "primary_link", "trunk", "trunk_link"],
                4.0,
                ["secondary", "secondary_link"],
                2.8,
                ["tertiary", "tertiary_link"],
                2.2,
                1.6,
              ],
            ],
          },
        });
      }

      const flightVisibility = showFlightPathRef.current ? "visible" : "none";
      if (!map.getSource("flight-path")) {
        map.addSource("flight-path", {
          type: "geojson",
          data: buildFlightPathGeoJson(keyframesRef.current, selectedFrameIdRef.current),
        });
      }
      if (!map.getLayer("flight-track-line")) {
        map.addLayer({
          id: "flight-track-line",
          type: "line",
          source: "flight-path",
          filter: ["==", ["get", "kind"], "track"],
          layout: { visibility: flightVisibility },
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
          layout: { visibility: flightVisibility },
          paint: {
            "circle-radius": ["case", ["==", ["get", "is_active"], true], 7.5, 4.5],
            "circle-color": ["case", ["==", ["get", "is_active"], true], "#38BDF8", "#14B8A6"],
            "circle-stroke-width": ["case", ["==", ["get", "is_active"], true], 2.5, 1.5],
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
            "fill-opacity": [
              "case",
              ["==", ["get", "review_status"], "rejected"],
              0.16,
              ["==", ["get", "is_selected"], true],
              0.82,
              0.54,
            ],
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
              ["==", ["get", "review_status"], "confirmed"],
              "#15803D",
              ["==", ["get", "review_status"], "rejected"],
              "#94A3B8",
              ["==", ["get", "intersects_road"], true],
              "#C084FC",
              "#FFFFFF",
            ],
            "line-width": [
              "case",
              ["==", ["get", "is_selected"], true],
              3.5,
              ["==", ["get", "review_status"], "confirmed"],
              2.6,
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
      minZoom: 7,
      maxZoom: 18.5,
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

    // Live cartographic coordinate & zoom HUD (throttled cleanly via rAF)
    let hudRaf = 0;
    map.on("mousemove", (ev) => {
      if (hudRaf) return;
      hudRaf = window.requestAnimationFrame(() => {
        hudRaf = 0;
        setCursorCoords({
          lat: ev.lngLat.lat,
          lon: ev.lngLat.lng,
          zoom: map.getZoom(),
        });
      });
    });
    map.on("zoom", () => {
      if (hudRaf) return;
      hudRaf = window.requestAnimationFrame(() => {
        hudRaf = 0;
        setCursorCoords((prev) =>
          prev
            ? { ...prev, zoom: map.getZoom() }
            : { lat: LEMBAH_ANAI_CENTER[1], lon: LEMBAH_ANAI_CENTER[0], zoom: map.getZoom() }
        );
      });
    });
    map.on("error", (ev) => {
      console.warn("MapLibre tile/style warning:", ev?.error?.message ?? ev);
    });

    mapRef.current = map;
    lastFittedMissionIdRef.current = null;
    return () => {
      if (hudRaf) window.cancelAnimationFrame(hudRaf);
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
    map.setStyle(nextStyle, { diff: false });
  }, [isDark, basemapMode, pmtilesUrl, corridorBbox, ensureOverlayLayers]);

  // Render clean offline city/hotspot labels only in Offline Topo mode (no glyphs PBF required)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || basemapMode !== "offline") return;

    const created: { marker: maplibregl.Marker; el: HTMLDivElement; major: boolean }[] = [];
    for (const item of SUMBAR_OFFLINE_LABELS) {
      const el = document.createElement("div");
      el.className = "pointer-events-none select-none";
      el.style.whiteSpace = "nowrap";
      el.style.fontSize = item.major ? "11px" : "10px";
      el.style.fontWeight = item.major ? "700" : "600";
      el.style.padding = item.major ? "2px 6px" : "1px 5px";
      el.style.borderRadius = "4px";
      el.style.letterSpacing = "0.01em";
      el.style.background = isDark ? "rgba(11, 18, 32, 0.78)" : "rgba(255, 255, 255, 0.85)";
      el.style.color = isDark ? "#F1F5F9" : "#0F172A";
      el.style.border = isDark
        ? "1px solid rgba(148, 163, 184, 0.35)"
        : "1px solid rgba(51, 65, 85, 0.25)";
      el.textContent = item.name;

      const marker = new maplibregl.Marker({ element: el, anchor: "center" })
        .setLngLat(item.coords)
        .addTo(map);
      created.push({ marker, el, major: Boolean(item.major) });
    }

    const syncLabelVisibility = () => {
      const z = map.getZoom();
      for (const entry of created) {
        entry.el.style.display = entry.major || z >= 11 ? "block" : "none";
      }
    };
    syncLabelVisibility();
    map.on("zoomend", syncLabelVisibility);

    return () => {
      map.off("zoomend", syncLabelVisibility);
      for (const entry of created) entry.marker.remove();
    };
  }, [basemapMode, isDark]);

  // Toggle OSM corridor road/river layer visibility interactively without style reload
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const vis = showOsmOverlay ? "visible" : "none";
    const applyVis = () => {
      for (const layerId of ["corridor-waterways", "corridor-roads-casing", "corridor-roads-line"]) {
        if (map.getLayer(layerId)) {
          map.setLayoutProperty(layerId, "visibility", vis);
        }
      }
    };
    if (map.isStyleLoaded()) applyVis();
    else map.once("styledata", applyVis);
  }, [showOsmOverlay]);

  // Toggle drone flight track & waypoint visibility interactively
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const vis = showFlightPath ? "visible" : "none";
    const applyVis = () => {
      for (const layerId of ["flight-track-line", "flight-waypoints"]) {
        if (map.getLayer(layerId)) {
          map.setLayoutProperty(layerId, "visibility", vis);
        }
      }
    };
    if (map.isStyleLoaded()) applyVis();
    else map.once("styledata", applyVis);
  }, [showFlightPath]);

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

  // Sync drone flight track & keyframe waypoints (highlighting active camera position)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const flightData = buildFlightPathGeoJson(keyframes, selectedFrameId);
    const applyFlight = () => {
      const src = map.getSource("flight-path") as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(flightData);
    };
    if (map.isStyleLoaded()) applyFlight();
    else map.once("styledata", applyFlight);
  }, [keyframes, selectedFrameId]);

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

  // Interactive vertex editing handles for selected Polygon
  // Initialize simplified draft ring when entering edit mode or changing target polygon
  useEffect(() => {
    if (!isEditingGeometry || !selectedPolyId || !geojson) {
      draftRingRef.current = null;
      return;
    }
    const targetFeature = geojson.features.find((f) => f.id === selectedPolyId);
    if (!targetFeature || targetFeature.geometry.type !== "Polygon") {
      draftRingRef.current = null;
      return;
    }
    const outerRing = (targetFeature.geometry.coordinates as number[][][])[0];
    if (!outerRing || outerRing.length < 4) return;

    const rawPts = outerRing.slice(0, -1).map((pt) => [pt[0], pt[1]]);
    // Uniformly simplify to <= 20 vertices so EVERY vertex in draftRing has a handle (no spikes!)
    const maxHandles = 20;
    let openPts = rawPts;
    if (rawPts.length > maxHandles) {
      const step = rawPts.length / maxHandles;
      openPts = [];
      for (let i = 0; i < maxHandles; i++) {
        openPts.push(rawPts[Math.floor(i * step)]);
      }
    }
    draftRingRef.current = [...openPts, [...openPts[0]]];
    setEditRingVersion((v) => v + 1);
  }, [isEditingGeometry, selectedPolyId, geojson]);

  useEffect(() => {
    const map = mapRef.current;
    const ring = draftRingRef.current;
    if (!map || !isEditingGeometry || !selectedPolyId || !ring || ring.length < 4) {
      return;
    }

    const pushDraftToMap = () => {
      const src = map.getSource("hazards") as maplibregl.GeoJSONSource | undefined;
      if (!src || !draftRingRef.current) return;
      src.setData({
        type: "FeatureCollection",
        features: filteredFeatures.map((f) => ({
          type: "Feature" as const,
          id: f.id,
          geometry:
            f.id === selectedPolyId
              ? { type: "Polygon" as const, coordinates: [draftRingRef.current!] }
              : f.geometry,
          properties: {
            ...f.properties,
            poly_id: f.id,
            is_selected: f.id === selectedPolyId,
          },
        })),
      });
    };

    pushDraftToMap();

    const openCount = ring.length - 1;
    const markers: maplibregl.Marker[] = [];

    for (let idx = 0; idx < openCount; idx++) {
      // 1. Primary draggable vertex handle (right-click or double-click to remove if > 3 pts)
      const el = document.createElement("div");
      el.title = "Geser titik · Klik kanan / 2x klik untuk hapus";
      el.style.width = "14px";
      el.style.height = "14px";
      el.style.borderRadius = "9999px";
      el.style.backgroundColor = "#38BDF8";
      el.style.border = "2px solid #FFFFFF";
      el.style.boxShadow = "0 1px 4px rgba(15, 23, 42, 0.5)";
      el.style.cursor = "grab";

      const marker = new maplibregl.Marker({ element: el, draggable: true })
        .setLngLat([ring[idx][0], ring[idx][1]])
        .addTo(map);

      marker.on("drag", () => {
        const lngLat = marker.getLngLat();
        if (!draftRingRef.current) return;
        draftRingRef.current[idx] = [lngLat.lng, lngLat.lat];
        if (idx === 0) {
          draftRingRef.current[draftRingRef.current.length - 1] = [lngLat.lng, lngLat.lat];
        }
        pushDraftToMap();
      });

      const removeVertex = (ev: MouseEvent) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (!draftRingRef.current || draftRingRef.current.length <= 4) return;
        const pts = draftRingRef.current.slice(0, -1);
        pts.splice(idx, 1);
        draftRingRef.current = [...pts, [...pts[0]]];
        setEditRingVersion((v) => v + 1);
      };
      el.addEventListener("contextmenu", removeVertex);
      el.addEventListener("dblclick", removeVertex);
      markers.push(marker);

      // 2. Midpoint "+" ghost handle to insert a new vertex cleanly
      const nextIdx = (idx + 1) % openCount;
      const midLon = (ring[idx][0] + ring[nextIdx][0]) * 0.5;
      const midLat = (ring[idx][1] + ring[nextIdx][1]) * 0.5;
      const midEl = document.createElement("div");
      midEl.title = "Klik untuk tambah titik baru";
      midEl.style.width = "10px";
      midEl.style.height = "10px";
      midEl.style.borderRadius = "9999px";
      midEl.style.backgroundColor = "rgba(56, 189, 248, 0.45)";
      midEl.style.border = "1.5px solid #FFFFFF";
      midEl.style.cursor = "pointer";

      const midMarker = new maplibregl.Marker({ element: midEl }).setLngLat([midLon, midLat]).addTo(map);
      midEl.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (!draftRingRef.current) return;
        const pts = draftRingRef.current.slice(0, -1);
        pts.splice(idx + 1, 0, [midLon, midLat]);
        draftRingRef.current = [...pts, [...pts[0]]];
        setEditRingVersion((v) => v + 1);
      });
      markers.push(midMarker);
    }

    return () => {
      for (const m of markers) m.remove();
    };
  }, [isEditingGeometry, selectedPolyId, editRingVersion, filteredFeatures]);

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

  const handleJumpToRegion = useCallback((regionId: string) => {
    const map = mapRef.current;
    const region = SUMBAR_HAZARD_REGIONS.find((r) => r.id === regionId);
    if (!map || !region) return;
    map.flyTo({ center: region.center, zoom: region.zoom, duration: 750 });
  }, []);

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
        <div className="pointer-events-none flex items-center gap-1.5 rounded-md border border-amber-500/50 bg-amber-50/95 px-2.5 py-1.5 text-xs font-medium text-amber-950 backdrop-blur-sm dark:border-amber-500/40 dark:bg-slate-950/90 dark:text-amber-200">
          <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden="true" />
          <span className="truncate">
            {geojson?.metadata.disclaimer ?? "Indikasi AI — Memerlukan Verifikasi Operator"}
          </span>
        </div>
        <div
          role="group"
          aria-label="Pilih Peta Dasar MapLibre"
          className="inline-flex w-fit flex-wrap items-center gap-1 rounded-md border border-slate-300 bg-white/95 p-1 text-xs backdrop-blur-sm dark:border-slate-700/80 dark:bg-slate-950/90"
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
              className={`min-h-[44px] rounded px-2.5 py-1 font-medium transition lg:min-h-[36px] ${
                basemapMode === mode.id
                  ? "bg-tealaction text-white"
                  : "text-slate-700 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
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
            className="ml-0.5 inline-flex min-h-[44px] items-center gap-1 rounded border border-slate-300 bg-slate-100 px-2.5 py-1 font-medium text-teal-800 hover:bg-slate-200 dark:border-slate-700 dark:bg-slate-900 dark:text-teal-300 dark:hover:bg-slate-800 lg:min-h-[36px]"
          >
            <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Fokus Misi</span>
          </button>
          <select
            aria-label="Lompat ke Wilayah Rawan Bencana Sumatera Barat"
            defaultValue=""
            onChange={(e) => {
              if (e.target.value) {
                handleJumpToRegion(e.target.value);
              }
            }}
            className="min-h-[44px] max-w-[200px] rounded border border-slate-300 bg-slate-100 px-2 py-1 text-xs font-medium text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 lg:min-h-[36px]"
          >
            <option value="">Wilayah Rawan Sumbar...</option>
            {SUMBAR_HAZARD_REGIONS.map((reg) => (
              <option key={reg.id} value={reg.id}>
                {reg.label}
              </option>
            ))}
          </select>
        </div>
        {basemapMode !== "offline" &&
        typeof navigator !== "undefined" &&
        navigator.onLine === false ? (
          <div className="w-fit rounded-md border border-amber-500/50 bg-amber-50/95 px-2.5 py-1 text-xs font-medium text-amber-900 dark:bg-slate-950/90 dark:text-amber-200">
            Perangkat sedang offline — beralihlah ke &ldquo;Offline Topo&rdquo; bila tile tidak muncul.
          </div>
        ) : null}
      </div>

      {/* Live Hover Inspection Pill + Cartographic Coordinate/Zoom HUD (clear of ScaleControl & Attribution) */}
      <div className="pointer-events-none absolute bottom-20 left-3 z-10 flex flex-col gap-1">
        {hoverInfo ? (
          <div className="max-w-[300px] truncate rounded-md border border-slate-300 bg-white/95 px-2.5 py-1 text-xs font-medium text-slate-900 backdrop-blur-sm dark:border-slate-600/80 dark:bg-slate-950/90 dark:text-slate-100">
            {hoverInfo}
          </div>
        ) : null}
        {cursorCoords ? (
          <div className="hidden w-fit rounded-md border border-slate-300/80 bg-white/90 px-2 py-0.5 font-mono text-[11px] tabular-nums text-slate-700 backdrop-blur-sm dark:border-slate-700/80 dark:bg-slate-950/85 dark:text-slate-300 sm:block">
            {cursorCoords.lat.toFixed(5)}°, {cursorCoords.lon.toFixed(5)}° · Z{" "}
            {cursorCoords.zoom.toFixed(1)} · UTM 47S
          </div>
        ) : null}
      </div>

      {/* Interactive Vertex Edit Floating Bar */}
      {isEditingGeometry && selectedPolyId ? (
        <div className="absolute bottom-3 left-1/2 z-20 flex -translate-x-1/2 items-center gap-2 rounded-lg border border-sky-500/60 bg-slate-950/95 px-3 py-1.5 text-xs text-white shadow-lg backdrop-blur-sm">
          <span className="font-medium text-sky-200">Mode Edit Batas — Geser titik biru</span>
          <button
            type="button"
            disabled={isSavingGeometry}
            onClick={() => {
              if (!onSaveGeometry || !draftRingRef.current) return;
              setIsSavingGeometry(true);
              void onSaveGeometry(selectedPolyId, [draftRingRef.current]).finally(() =>
                setIsSavingGeometry(false)
              );
            }}
            className="min-h-[32px] rounded bg-tealaction px-2.5 py-1 font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
          >
            {isSavingGeometry ? "Menyimpan..." : "Simpan Batas"}
          </button>
          <button
            type="button"
            disabled={isSavingGeometry}
            onClick={() => onCancelEditGeometry?.()}
            className="min-h-[32px] rounded border border-slate-600 px-2.5 py-1 font-medium text-slate-200 hover:bg-slate-800"
          >
            Batal
          </button>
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
              {HAZARD_CLASSES.map((cls) => (
                <label
                  key={cls.key}
                  className="flex min-h-[36px] cursor-pointer items-center gap-2 rounded px-1 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/60 lg:min-h-[28px]"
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
              <label className="mb-1 flex min-h-[32px] cursor-pointer items-center gap-2 rounded px-1 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/60 lg:min-h-[26px]">
                <input
                  type="checkbox"
                  checked={showOsmOverlay}
                  onChange={() => setShowOsmOverlay((prev) => !prev)}
                  className="h-3.5 w-3.5 rounded border-slate-400 accent-teal-700"
                />
                <span className="truncate font-medium">Overlay Jalan & Sungai OSM</span>
              </label>
              <label className="mb-1 flex min-h-[32px] cursor-pointer items-center gap-2 rounded px-1 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/60 lg:min-h-[26px]">
                <input
                  type="checkbox"
                  checked={showFlightPath}
                  onChange={() => setShowFlightPath((prev) => !prev)}
                  className="h-3.5 w-3.5 rounded border-slate-400 accent-teal-700"
                />
                <span className="inline-block w-3.5 border-t-2 border-dashed border-teal-400" aria-hidden="true" />
                <span className="truncate font-medium">Jalur Terbang Drone</span>
              </label>
              <div className="flex items-center gap-2 py-0.5">
                <span className="inline-block h-1 w-4 rounded bg-amber-500" aria-hidden="true" />
                <span>Jalan Utama / Nasional</span>
              </div>
              <div className="flex items-center gap-2 py-0.5">
                <span className="inline-block h-1 w-4 rounded bg-sky-500" aria-hidden="true" />
                <span>Sungai / Alur Air</span>
              </div>
              <div className="mt-1.5 grid grid-cols-2 gap-x-2 gap-y-0.5 border-t border-slate-200/80 pt-1.5 text-[10px] dark:border-posko-border">
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full border border-sky-400 bg-sky-400/30" aria-hidden="true" />
                  Dipilih
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full border border-emerald-700 bg-emerald-700/30" aria-hidden="true" />
                  Terkonfirmasi
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full border border-purple-400 bg-purple-400/30" aria-hidden="true" />
                  Potong Jalan
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full border border-slate-400 bg-slate-400/30" aria-hidden="true" />
                  Ditolak
                </span>
              </div>
            </div>
          </div>
        ) : null}
      </aside>
    </section>
  );
}
