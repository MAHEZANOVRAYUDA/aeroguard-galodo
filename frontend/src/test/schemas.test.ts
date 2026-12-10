import { describe, expect, it } from "vitest";
import {
  AuthStatusSchema,
  BasemapInfoSchema,
  GeoJsonFeatureCollectionSchema,
  MissionListResponseSchema,
  SimulateIngestResponseSchema,
  SystemHealthSchema,
} from "../shared/api/schemas";

describe("Frontend Zod schemas match Backend Pydantic contracts", () => {
  it("validates SystemHealthResponse payload", () => {
    const payload = {
      status: "ONLINE",
      app_env: "laptop_dev",
      inference_backend: "onnx",
      model_path: "models/galodo_seg.onnx",
      model_version: "galodo-seg-mvp-v0.1",
      model_size_bytes: 274,
      is_mvp_stub: true,
      temperature: 1.25,
      camera_calibrated: false,
      telemetry: {
        recorded_at: "2026-12-10T03:00:00Z",
        cpu_temp_c: null,
        npu_temp_c: null,
        ram_used_mb: 120.5,
        ssd_free_gb: 85.2,
        battery_pct: null,
        network_state: "offline",
      },
      sync_queue: { pending: 0, failed: 0, sent: 0 },
      telemetry_age_sec: 1,
      telemetry_stale: false,
    };
    expect(SystemHealthSchema.safeParse(payload).success).toBe(true);
  });

  it("validates MissionListResponse, GeoJsonFeatureCollection, BasemapInfo, and AuthStatus", () => {
    const missionsPayload = {
      total: 1,
      limit: 50,
      offset: 0,
      items: [
        {
          mission_id: "MSN-001",
          name: "Uji Lembah Anai",
          location_name: "Lembah Anai",
          flight_mode: "nadir",
          recorded_at: "2026-12-10T03:00:00Z",
          ingested_at: "2026-12-10T03:01:00Z",
          status: "COMPLETED",
          total_flood_m2: 120.5,
          total_landslide_m2: 0,
          blocked_roads_count: 1,
          baseline_mission_id: null,
          is_simulation: true,
        },
      ],
    };
    expect(MissionListResponseSchema.safeParse(missionsPayload).success).toBe(true);

    const geojsonPayload = {
      type: "FeatureCollection",
      metadata: {
        mission_id: "MSN-001",
        location: "Lembah Anai",
        generated_at: "2026-12-10T03:01:00Z",
        inference_backend: "onnx",
        model_version: "v0.1",
        disclaimer: "Indikasi AI",
      },
      features: [
        {
          type: "Feature",
          id: "POLY-1",
          geometry: { type: "Polygon", coordinates: [[[100.3, -0.4], [100.31, -0.4], [100.3, -0.4]]] },
          properties: {
            hazard_class: "flood_galodo",
            confidence_cal: 0.91,
            area_m2: 120.5,
            intersects_road: true,
            road_name: "Jalan Raya",
            frame_id: "FRM-1",
            review_status: "pending",
          },
        },
      ],
    };
    expect(GeoJsonFeatureCollectionSchema.safeParse(geojsonPayload).success).toBe(true);
    expect(
      BasemapInfoSchema.safeParse({
        pmtiles_available: true,
        pmtiles_url: "/tiles/sumbar_offline.pmtiles",
        roads_available: true,
        roads_url: "/api/v1/gis/roads",
        corridor_bbox: [99.55, -2.25, 101.45, 0.35],
      }).success
    ).toBe(true);
    expect(AuthStatusSchema.safeParse({ auth_required: false, authenticated: true }).success).toBe(true);
    expect(
      SimulateIngestResponseSchema.safeParse({
        mission_id: "MSN-001",
        status: "COMPLETED",
        message: "ok",
      }).success
    ).toBe(true);
  });
});
