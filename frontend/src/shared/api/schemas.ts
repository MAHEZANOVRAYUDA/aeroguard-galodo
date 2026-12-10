import { z } from "zod";

export const AuthStatusSchema = z.object({
  auth_required: z.boolean(),
  authenticated: z.boolean(),
});

export const SystemHealthSchema = z
  .object({
    status: z.enum(["ONLINE", "DEGRADED", "OFFLINE"]),
    app_env: z.enum(["laptop_dev", "rpi_field"]),
    inference_backend: z.enum(["onnx", "hailo", "mock"]),
    model_path: z.string(),
    model_version: z.string().optional(),
    model_size_bytes: z.number().optional(),
    is_mvp_stub: z.boolean().optional(),
    temperature: z.number().optional(),
    camera_calibrated: z.boolean().optional(),
    telemetry: z
      .object({
        recorded_at: z.string().nullable(),
        cpu_temp_c: z.number().nullable(),
        npu_temp_c: z.number().nullable(),
        ram_used_mb: z.number(),
        ssd_free_gb: z.number(),
        battery_pct: z.number().nullable(),
        network_state: z.enum(["offline", "lan", "online"]),
      })
      .passthrough(),
    sync_queue: z
      .object({
        pending: z.number(),
        failed: z.number(),
        sent: z.number(),
      })
      .passthrough(),
    telemetry_age_sec: z.number().nullable().optional(),
    telemetry_stale: z.boolean().optional(),
  })
  .passthrough();

export const MissionSummarySchema = z
  .object({
    mission_id: z.string(),
    name: z.string(),
    location_name: z.string(),
    flight_mode: z.enum(["nadir", "oblique"]),
    recorded_at: z.string(),
    ingested_at: z.string(),
    status: z.enum(["PENDING", "PROCESSING", "COMPLETED", "FAILED"]),
    total_flood_m2: z.number(),
    total_landslide_m2: z.number(),
    blocked_roads_count: z.number(),
    baseline_mission_id: z.string().nullable(),
    is_simulation: z.boolean().optional(),
  })
  .passthrough();

export const MissionListResponseSchema = z
  .object({
    total: z.number(),
    limit: z.number(),
    offset: z.number(),
    items: z.array(MissionSummarySchema),
  })
  .passthrough();

export const SimulateIngestResponseSchema = z
  .object({
    mission_id: z.string(),
    status: z.string(),
    message: z.string(),
  })
  .passthrough();

export const BasemapInfoSchema = z
  .object({
    pmtiles_available: z.boolean(),
    pmtiles_url: z.string().nullable(),
    roads_available: z.boolean(),
    roads_url: z.string().nullable(),
    corridor_bbox: z.array(z.number()),
  })
  .passthrough();

export const GeoJsonFeatureCollectionSchema = z
  .object({
    type: z.literal("FeatureCollection"),
    metadata: z
      .object({
        mission_id: z.string(),
        location: z.string(),
      })
      .passthrough(),
    features: z.array(
      z
        .object({
          type: z.literal("Feature"),
          id: z.string(),
          geometry: z.object({ type: z.enum(["Polygon", "MultiPolygon"]) }).passthrough(),
          properties: z
            .object({
              hazard_class: z.string(),
              confidence_cal: z.number(),
              area_m2: z.number(),
            })
            .passthrough(),
        })
        .passthrough()
    ),
  })
  .passthrough();

export const PolygonGeometryUpdateResponseSchema = z
  .object({
    poly_id: z.string(),
    area_m2: z.number(),
    centroid_lat: z.number(),
    centroid_lon: z.number(),
    intersects_road: z.boolean(),
    road_name: z.string().nullable().optional(),
  })
  .passthrough();
