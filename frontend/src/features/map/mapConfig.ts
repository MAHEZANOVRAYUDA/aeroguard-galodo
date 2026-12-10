import maplibregl from "maplibre-gl";
import { Protocol } from "pmtiles";
import {
  HAZARD_CLASSES,
  type GeoJsonFeature,
  type KeyframeItem,
} from "../../entities/mission/types";

export const LEMBAH_ANAI_CENTER: [number, number] = [100.3419, -0.4782];
export const DEFAULT_CORRIDOR_BBOX: readonly number[] = [99.55, -2.25, 101.45, 0.35];
export const EMPTY_FC: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

export interface SumbarRegionPreset {
  id: string;
  label: string;
  center: [number, number];
  zoom: number;
}

export const SUMBAR_HAZARD_REGIONS: readonly SumbarRegionPreset[] = [
  { id: "lembah_anai", label: "Lembah Anai (Tanah Datar)", center: [100.3419, -0.4782], zoom: 14.5 },
  { id: "padang_lubuk_minturun", label: "Padang — Lubuk Minturun", center: [100.398, -0.835], zoom: 14 },
  { id: "padang_kuranji", label: "Padang — Kuranji", center: [100.402, -0.902], zoom: 14 },
  { id: "padang_limau_manis", label: "Padang — Limau Manis (Pauh)", center: [100.458, -0.916], zoom: 14 },
  { id: "padang_lubuk_kilangan", label: "Padang — Lubuk Kilangan", center: [100.445, -0.955], zoom: 13.8 },
  { id: "batang_anai", label: "Padang Pariaman — Batang Anai", center: [100.312, -0.772], zoom: 13.5 },
  { id: "agam_marapi", label: "Agam — Marapi / Bukik Batabuah", center: [100.412, -0.356], zoom: 13.5 },
  { id: "agam_malalak", label: "Agam — Malalak / Maninjau", center: [100.245, -0.375], zoom: 12.8 },
  { id: "tanah_datar", label: "Tanah Datar — Batusangkar", center: [100.596, -0.456], zoom: 13 },
  { id: "pessel_tarusan", label: "Pesisir Selatan — Tarusan & Bayang", center: [100.495, -1.245], zoom: 12.5 },
  { id: "pessel_painan", label: "Pesisir Selatan — Painan & Lengayang", center: [100.62, -1.52], zoom: 11.5 },
  { id: "solok_sitinjau", label: "Solok — Sitinjau Lauik & Gn. Talang", center: [100.62, -0.95], zoom: 12.5 },
  { id: "solok_selatan", label: "Solok Selatan — Muara Labuh / Sangir", center: [101.07, -1.49], zoom: 12.5 },
  { id: "kelok9", label: "50 Kota — Kelok 9 & Harau", center: [100.698, -0.069], zoom: 13 },
  { id: "pasaman_talamau", label: "Pasaman — Gn. Talamau / Simpang Ampek", center: [99.98, 0.08], zoom: 12 },
  { id: "pasaman_lubuk_sikaping", label: "Pasaman — Lubuk Sikaping & Rao", center: [100.168, 0.135], zoom: 12 },
  { id: "sijunjung_muaro", label: "Sijunjung — Muaro Sijunjung", center: [100.975, -0.695], zoom: 12.5 },
  { id: "dharmasraya_pulau_punjung", label: "Dharmasraya — Pulau Punjung", center: [101.495, -0.965], zoom: 12 },
  { id: "mentawai_tuapejat", label: "Kep. Mentawai — Tuapejat (Sipora)", center: [99.585, -2.035], zoom: 11.5 },
  { id: "sumbar_all", label: "Seluruh Sumatera Barat (Overview)", center: [100.25, -1.15], zoom: 7.4 },
] as const;

export const SUMBAR_OFFLINE_LABELS: readonly { name: string; coords: [number, number]; major?: boolean }[] = [
  { name: "Padang", coords: [100.354, -0.947], major: true },
  { name: "Lubuk Minturun", coords: [100.398, -0.835] },
  { name: "Kuranji", coords: [100.402, -0.902] },
  { name: "Limau Manis", coords: [100.458, -0.916] },
  { name: "Lubuk Kilangan", coords: [100.445, -0.955] },
  { name: "Batang Anai", coords: [100.312, -0.772] },
  { name: "Lembah Anai", coords: [100.3419, -0.4782] },
  { name: "Pariaman", coords: [100.12, -0.62], major: true },
  { name: "Padang Panjang", coords: [100.402, -0.463], major: true },
  { name: "Bukittinggi", coords: [100.369, -0.305], major: true },
  { name: "Batusangkar", coords: [100.596, -0.456], major: true },
  { name: "Payakumbuh", coords: [100.632, -0.217], major: true },
  { name: "Sawahlunto", coords: [100.778, -0.683], major: true },
  { name: "Muaro Sijunjung", coords: [100.975, -0.695], major: true },
  { name: "Pulau Punjung", coords: [101.495, -0.965], major: true },
  { name: "Solok", coords: [100.656, -0.799], major: true },
  { name: "Painan", coords: [100.576, -1.351], major: true },
  { name: "Muara Labuh", coords: [101.07, -1.49], major: true },
  { name: "Simpang Ampek", coords: [99.82, 0.08], major: true },
  { name: "Lubuk Sikaping", coords: [100.168, 0.135], major: true },
  { name: "Tuapejat (Mentawai)", coords: [99.585, -2.035], major: true },
];

export const ACTIVE_HAZARD_FILTERS = HAZARD_CLASSES.filter((c) => c.key !== "normal_water");

let pmtilesProtocolRegistered = false;
export function ensurePmtilesProtocol(): void {
  if (pmtilesProtocolRegistered) return;
  try {
    const protocol = new Protocol();
    maplibregl.addProtocol("pmtiles", protocol.tile);
    pmtilesProtocolRegistered = true;
  } catch {
    // Safe fallback if protocol already registered in hot-reload
  }
}

function buildSumbarReferenceGrid(corridorBbox: readonly number[]): GeoJSON.FeatureCollection {
  const [minLon, minLat, maxLon, maxLat] =
    corridorBbox.length === 4 ? corridorBbox : DEFAULT_CORRIDOR_BBOX;
  const span = Math.max(maxLon - minLon, maxLat - minLat);
  const step = span > 1.0 ? 0.25 : span > 0.3 ? 0.05 : 0.01;
  const features: GeoJSON.Feature[] = [];
  for (let lon = minLon; lon <= maxLon + 1e-6; lon += step) {
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [Number(lon.toFixed(4)), minLat],
          [Number(lon.toFixed(4)), maxLat],
        ],
      },
    });
  }
  for (let lat = minLat; lat <= maxLat + 1e-6; lat += step) {
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [minLon, Number(lat.toFixed(4))],
          [maxLon, Number(lat.toFixed(4))],
        ],
      },
    });
  }
  return { type: "FeatureCollection", features };
}

export type BasemapMode = "offline" | "street" | "satellite";

export function buildMapStyle(
  isDark: boolean,
  pmtilesUrl: string | null,
  basemapMode: BasemapMode,
  corridorBbox: readonly number[]
): maplibregl.StyleSpecification {
  const [minLon, minLat, maxLon, maxLat] =
    corridorBbox.length === 4 ? corridorBbox : [100.28, -0.55, 100.44, -0.42];

  const themeParam = isDark ? "dark" : "light";
  const bboxTag = `${minLon.toFixed(2)}_${minLat.toFixed(2)}_${maxLon.toFixed(2)}_${maxLat.toFixed(2)}`;
  const sources: maplibregl.StyleSpecification["sources"] = {
    "offline-demnas": {
      type: "raster",
      tiles: [`/api/v1/gis/hillshade/{z}/{x}/{y}.png?theme=${themeParam}&v=${bboxTag}`],
      tileSize: 256,
      minzoom: 7,
      maxzoom: 15,
    },
    "offline-grid": {
      type: "geojson",
      data: buildSumbarReferenceGrid(corridorBbox),
    },
  };

  const layers: maplibregl.LayerSpecification[] = [
    {
      id: "offline-background",
      type: "background",
      paint: { "background-color": isDark ? "#0D1B2C" : "#BAD8EE" },
    },
    {
      id: "offline-demnas-layer",
      type: "raster",
      source: "offline-demnas",
      paint: { "raster-opacity": 1.0, "raster-fade-duration": 0 },
    },
    {
      id: "offline-grid-lines",
      type: "line",
      source: "offline-grid",
      minzoom: 8,
      paint: {
        "line-color": isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(30, 58, 95, 0.12)",
        "line-width": 0.75,
      },
    },
  ];

  if (basemapMode === "street") {
    sources["online-street"] = {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 18,
      attribution: "© OpenStreetMap contributors",
    };
    layers.push({
      id: "online-street-layer",
      type: "raster",
      source: "online-street",
      paint: { "raster-opacity": isDark ? 0.85 : 0.96 },
    });
  } else if (basemapMode === "satellite") {
    sources["online-satellite"] = {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      maxzoom: 18,
      attribution: "Tiles © Esri — World Imagery & Reference",
    };
    sources["online-satellite-labels"] = {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      maxzoom: 17,
    };
    layers.push(
      {
        id: "online-satellite-layer",
        type: "raster",
        source: "online-satellite",
        paint: { "raster-opacity": 0.96 },
      },
      {
        id: "online-satellite-labels-layer",
        type: "raster",
        source: "online-satellite-labels",
        paint: { "raster-opacity": 0.9 },
      }
    );
  }

  if (pmtilesUrl && basemapMode === "offline") {
    const absUrl = `${window.location.origin}${pmtilesUrl}`;
    sources["sumbar-pmtiles"] = {
      type: "vector",
      url: `pmtiles://${absUrl}`,
      minzoom: 8,
      maxzoom: 13,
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

export function buildFlightPathGeoJson(
  keyframes: KeyframeItem[],
  selectedFrameId: string | null = null
): GeoJSON.FeatureCollection {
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
      properties: {
        kind: "waypoint",
        frame_id: kf.frame_id,
        alt_agl: kf.alt_agl,
        is_active: selectedFrameId !== null && kf.frame_id === selectedFrameId,
      },
      geometry: { type: "Point", coordinates: [kf.lon, kf.lat] },
    });
  }
  return { type: "FeatureCollection", features };
}

function forEachFeatureCoord(
  feature: GeoJsonFeature,
  cb: (lon: number, lat: number) => void
): void {
  if (feature.geometry.type === "Polygon") {
    for (const ring of feature.geometry.coordinates) {
      for (const [lon, lat] of ring) cb(lon, lat);
    }
  } else {
    for (const poly of feature.geometry.coordinates) {
      for (const ring of poly) {
        for (const [lon, lat] of ring) cb(lon, lat);
      }
    }
  }
}

export function computeGeoJsonBounds(
  features: GeoJsonFeature[],
  keyframes: KeyframeItem[]
): maplibregl.LngLatBoundsLike | null {
  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;

  for (const f of features) {
    forEachFeatureCoord(f, (lon, lat) => {
      if (lon < minLon) minLon = lon;
      if (lon > maxLon) maxLon = lon;
      if (lat < minLat) minLat = lat;
      if (lat > maxLat) maxLat = lat;
    });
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

export function computeFeatureCenter(feature: GeoJsonFeature): [number, number] | null {
  const ring =
    feature.geometry.type === "Polygon"
      ? feature.geometry.coordinates?.[0]
      : feature.geometry.coordinates?.[0]?.[0];
  if (!ring || ring.length === 0) return null;
  let sumLon = 0;
  let sumLat = 0;
  for (const [lon, lat] of ring) {
    sumLon += lon;
    sumLat += lat;
  }
  return [sumLon / ring.length, sumLat / ring.length];
}
