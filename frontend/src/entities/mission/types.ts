export type HazardClassKey =
  | "background"
  | "normal_water"
  | "flood_galodo"
  | "landslide_scar"
  | "debris_blocked_road"
  | "affected_structure";

export type ReviewStatus = "pending" | "confirmed" | "rejected";

export interface HazardClassMeta {
  key: HazardClassKey;
  label: string;
  shortLabel: string;
  color: string;
  priority: number;
}

export const HAZARD_CLASSES: readonly HazardClassMeta[] = [
  {
    key: "flood_galodo",
    label: "Genangan / Arus Lumpur Galodo",
    shortLabel: "Banjir / Galodo",
    color: "#EA580C",
    priority: 1,
  },
  {
    key: "landslide_scar",
    label: "Longsor / Lereng Terbuka",
    shortLabel: "Longsor",
    color: "#DC2626",
    priority: 2,
  },
  {
    key: "debris_blocked_road",
    label: "Material Kayu/Batu & Jalan Terblokir",
    shortLabel: "Jalan Putus",
    color: "#9333EA",
    priority: 3,
  },
  {
    key: "affected_structure",
    label: "Bangunan / Infrastruktur Terdampak",
    shortLabel: "Bangunan",
    color: "#EAB308",
    priority: 4,
  },
  {
    key: "normal_water",
    label: "Sungai / Alur Air Normal",
    shortLabel: "Air Normal",
    color: "#0284C7",
    priority: 5,
  },
] as const;

export const HAZARD_COLOR_MAP: Record<string, string> = {
  background: "#64748B",
  normal_water: "#0284C7",
  flood_galodo: "#EA580C",
  landslide_scar: "#DC2626",
  debris_blocked_road: "#9333EA",
  affected_structure: "#EAB308",
};

export interface ProblemDetail {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance: string;
}

export interface SystemHealth {
  status: "ONLINE" | "DEGRADED" | "OFFLINE";
  app_env: "laptop_dev" | "rpi_field";
  inference_backend: "onnx" | "hailo" | "mock";
  model_path: string;
  model_version?: string;
  model_size_bytes?: number;
  is_mvp_stub?: boolean;
  temperature?: number;
  camera_calibrated?: boolean;
  telemetry: {
    recorded_at: string | null;
    cpu_temp_c: number | null;
    npu_temp_c: number | null;
    ram_used_mb: number;
    ssd_free_gb: number;
    battery_pct: number | null;
    network_state: "offline" | "lan" | "online";
  };
  sync_queue: {
    pending: number;
    failed: number;
    sent: number;
  };
  telemetry_age_sec?: number | null;
  telemetry_stale?: boolean;
}

export interface MissionSummary {
  mission_id: string;
  name: string;
  location_name: string;
  flight_mode: "nadir" | "oblique";
  recorded_at: string;
  ingested_at: string;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
  total_flood_m2: number;
  total_landslide_m2: number;
  blocked_roads_count: number;
  baseline_mission_id: string | null;
  is_simulation?: boolean;
}

export interface MissionListResponse {
  total: number;
  limit: number;
  offset: number;
  items: MissionSummary[];
}

export type GeoJsonHazardGeometry =
  | {
      type: "Polygon";
      coordinates: number[][][];
    }
  | {
      type: "MultiPolygon";
      coordinates: number[][][][];
    };

export interface GeoJsonFeature {
  type: "Feature";
  id: string;
  geometry: GeoJsonHazardGeometry;
  properties: {
    hazard_class: string;
    confidence_cal: number;
    area_m2: number;
    intersects_road: boolean;
    road_name: string | null;
    frame_id: string;
    review_status: ReviewStatus;
    source_count?: number;
    member_poly_ids?: string[];
  };
}

export interface GeoJsonFeatureCollection {
  type: "FeatureCollection";
  metadata: {
    mission_id: string;
    location: string;
    generated_at: string;
    inference_backend: string;
    model_version: string;
    disclaimer: string;
  };
  features: GeoJsonFeature[];
}

export interface KeyframeItem {
  frame_id: string;
  mission_id: string;
  timestamp_sec: number;
  lat: number;
  lon: number;
  alt_msl: number | null;
  alt_agl: number;
  heading_deg: number;
  blur_score: number;
  inference_ms: number;
  raw_img_url: string;
  overlay_img_url: string;
}

export interface KeyframeListResponse {
  mission_id: string;
  total: number;
  items: KeyframeItem[];
}

export interface SimulateIngestResponse {
  mission_id: string;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
  message: string;
}

export interface ChangeDeltaItem {
  change_type: "NEW_LANDSLIDE" | "FLOOD_EXPANSION" | "CHANNEL_BLOCKAGE";
  pixel_count: number;
  area_m2?: number;
  area_ratio: number;
  bbox_xywh: number[];
}

export interface ChangePairItem {
  baseline_frame_id: string;
  current_frame_id: string;
  distance_m: number;
  alignment_status: "ALIGNED" | "UNALIGNED";
  detector_used: "AKAZE" | "ORB" | "NONE";
  inliers: number;
  before_img_url: string;
  after_img_url: string;
  before_raw_img_url?: string | null;
  after_raw_img_url?: string | null;
  warped_before_overlay_url?: string | null;
  warped_before_raw_url?: string | null;
  deltas: ChangeDeltaItem[];
}

export interface MissionChangesResponse {
  mission_id: string;
  baseline_mission_id: string;
  total_pairs: number;
  aligned_pairs: number;
  pairs: ChangePairItem[];
}

export interface BasemapInfo {
  pmtiles_available: boolean;
  pmtiles_url: string | null;
  roads_available: boolean;
  roads_url: string | null;
  corridor_bbox: number[];
}
