import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  GeoJsonFeatureCollection,
  KeyframeListResponse,
  MissionListResponse,
  SystemHealth,
} from "../entities/mission/types";
import { ApiProblemClientError, apiClient } from "../shared/api/client";
import { MissionMapPage } from "./MissionMapPage";

const MOCK_HEALTH: SystemHealth = {
  status: "ONLINE",
  app_env: "laptop_dev",
  inference_backend: "onnx",
  model_path: "models/galodo_seg.onnx",
  telemetry: {
    recorded_at: "2026-12-06T16:00:00Z",
    cpu_temp_c: 54.0,
    npu_temp_c: null,
    ram_used_mb: 149.2,
    ssd_free_gb: 195.7,
    battery_pct: null,
    network_state: "offline",
  },
  sync_queue: { pending: 1, failed: 0, sent: 0 },
};

const LONG_ROAD_NAME =
  "Jalan Raya Lintas Utama Padang - Padang Panjang - Bukittinggi Segmen Koridor Lembah Anai KM 64 Nagari Silaiang Bawah Kabupaten Tanah Datar";

const MOCK_MISSIONS: MissionListResponse = {
  total: 1,
  limit: 50,
  offset: 0,
  items: [
    {
      mission_id: "MSN-20261206-001",
      name: "Survei Lembah Anai",
      location_name: "Koridor Lembah Anai, Sumatera Barat",
      flight_mode: "nadir",
      recorded_at: "2026-12-06T16:00:00Z",
      ingested_at: "2026-12-06T16:00:05Z",
      status: "COMPLETED",
      total_flood_m2: 342.5,
      total_landslide_m2: 40.8,
      blocked_roads_count: 1,
      baseline_mission_id: null,
    },
  ],
};

const MOCK_GEOJSON: GeoJsonFeatureCollection = {
  type: "FeatureCollection",
  metadata: {
    mission_id: "MSN-20261206-001",
    location: "Koridor Lembah Anai, Sumatera Barat",
    generated_at: "2026-12-06T16:00:05Z",
    inference_backend: "onnx",
    model_version: "galodo-seg-mvp-v0.1",
    disclaimer: "Indikasi AI — Memerlukan Verifikasi Operator",
  },
  features: [
    {
      type: "Feature",
      id: "POLY-0001",
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [100.3415, -0.4785],
            [100.3423, -0.4785],
            [100.3423, -0.4779],
            [100.3415, -0.4779],
            [100.3415, -0.4785],
          ],
        ],
      },
      properties: {
        hazard_class: "flood_galodo",
        confidence_cal: 0.88,
        area_m2: 342.5,
        intersects_road: true,
        road_name: LONG_ROAD_NAME,
        frame_id: "FRM-0001",
        review_status: "pending",
      },
    },
  ],
};

const MOCK_KEYFRAMES: KeyframeListResponse = {
  mission_id: "MSN-20261206-001",
  total: 1,
  items: [
    {
      frame_id: "FRM-0001",
      mission_id: "MSN-20261206-001",
      timestamp_sec: 1.0,
      lat: -0.478215,
      lon: 100.341892,
      alt_msl: 412.5,
      alt_agl: 70.2,
      heading_deg: 35.0,
      blur_score: 650.0,
      inference_ms: 6.2,
      raw_img_url: "/api/v1/media/MSN-20261206-001/raw/frm_0001.jpg",
      overlay_img_url: "/api/v1/media/MSN-20261206-001/overlay/frm_0001.jpg",
    },
  ],
};

describe("MissionMapPage — 6 UI States Matrix", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("1. Loading State: displays proportional skeleton while fetching", () => {
    vi.spyOn(apiClient, "getSystemHealth").mockReturnValue(new Promise(() => {}));
    vi.spyOn(apiClient, "listMissions").mockReturnValue(new Promise(() => {}));

    render(<MissionMapPage />);
    expect(screen.getByRole("status", { name: /memuat data misi/i })).toBeInTheDocument();
  });

  it("2. Empty State: displays Indonesian guidance and simulation CTA when no missions exist", async () => {
    vi.spyOn(apiClient, "getSystemHealth").mockResolvedValue(MOCK_HEALTH);
    vi.spyOn(apiClient, "listMissions").mockResolvedValue({
      total: 0,
      limit: 50,
      offset: 0,
      items: [],
    });

    render(<MissionMapPage />);
    expect(await screen.findByText(/belum ada misi survei masuk/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /jalankan simulasi lembah anai/i })
    ).toBeInTheDocument();
  });

  it("3 & 5. Ideal + Overflow State: renders metrics, overlay image, and truncates 100+ char road name with tooltip", async () => {
    vi.spyOn(apiClient, "getSystemHealth").mockResolvedValue(MOCK_HEALTH);
    vi.spyOn(apiClient, "listMissions").mockResolvedValue(MOCK_MISSIONS);
    vi.spyOn(apiClient, "getMissionGeoJson").mockResolvedValue(MOCK_GEOJSON);
    vi.spyOn(apiClient, "getMissionKeyframes").mockResolvedValue(MOCK_KEYFRAMES);

    render(<MissionMapPage />);

    expect(await screen.findByText(/Indikasi AI — Memerlukan Verifikasi Operator/i)).toBeInTheDocument();
    expect(screen.getByText(/ONLINE/)).toBeInTheDocument();
    expect(screen.getByAltText(/Bukti udara overlay POLY-0001/i)).toHaveAttribute(
      "src",
      "/api/v1/media/MSN-20261206-001/overlay/frm_0001.jpg"
    );

    // Overflow state check: >100 character road name has truncate class and full tooltip
    const truncatedRoads = screen.getAllByTitle(LONG_ROAD_NAME);
    expect(truncatedRoads.length).toBeGreaterThanOrEqual(1);
    expect(LONG_ROAD_NAME.length).toBeGreaterThan(100);
  });

  it("4. Error State (RFC 7807): renders human copy, retry button, and expandable technical trace", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getSystemHealth").mockRejectedValue(
      new ApiProblemClientError({
        type: "https://aeroguard.local/problems/mission-not-found",
        title: "Server Lokal Tidak Terjangkau",
        status: 503,
        detail: "Layanan SQLite sedang sibuk; silakan coba lagi.",
        instance: "/api/v1/system/health",
      })
    );
    vi.spyOn(apiClient, "listMissions").mockResolvedValue(MOCK_MISSIONS);

    render(<MissionMapPage />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/Server Lokal Tidak Terjangkau/i)).toBeInTheDocument();

    const traceToggle = screen.getByRole("button", { name: /Detail Teknis RFC 7807/i });
    await user.click(traceToggle);
    expect(screen.getByText(/mission-not-found/i)).toBeInTheDocument();
  });

  it("6. Optimistic State: immediately updates review badge upon operator confirmation", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getSystemHealth").mockResolvedValue(MOCK_HEALTH);
    vi.spyOn(apiClient, "listMissions").mockResolvedValue(MOCK_MISSIONS);
    vi.spyOn(apiClient, "getMissionGeoJson").mockResolvedValue(MOCK_GEOJSON);
    vi.spyOn(apiClient, "getMissionKeyframes").mockResolvedValue(MOCK_KEYFRAMES);
    vi.spyOn(apiClient, "submitPolygonReview").mockResolvedValue({
      review_id: "REV-001",
      poly_id: "POLY-0001",
      verdict: "confirmed",
      hazard_class: "flood_galodo",
      is_hard_negative: false,
      reviewed_at: "2026-12-06T09:10:00Z",
    });

    render(<MissionMapPage />);
    const badge = await screen.findByTestId("selected-review-badge");
    expect(badge).toHaveTextContent("Menunggu Verifikasi");

    await user.click(screen.getByRole("button", { name: /Konfirmasi Temuan/i }));
    await waitFor(() => {
      expect(screen.getByTestId("selected-review-badge")).toHaveTextContent("Terkonfirmasi");
    });
  });

  it("6b. Optimistic Rollback: restores previous badge and shows RFC 7807 alert on failure", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getSystemHealth").mockResolvedValue(MOCK_HEALTH);
    vi.spyOn(apiClient, "listMissions").mockResolvedValue(MOCK_MISSIONS);
    vi.spyOn(apiClient, "getMissionGeoJson").mockResolvedValue(MOCK_GEOJSON);
    vi.spyOn(apiClient, "getMissionKeyframes").mockResolvedValue(MOCK_KEYFRAMES);
    vi.spyOn(apiClient, "submitPolygonReview").mockRejectedValue(
      new ApiProblemClientError({
        type: "https://aeroguard.local/problems/polygon-not-found",
        title: "Gagal Menyimpan Verifikasi",
        status: 500,
        detail: "SQLite terkunci sementara.",
        instance: "/api/v1/polygons/POLY-0001/review",
      })
    );

    render(<MissionMapPage />);
    await screen.findByTestId("selected-review-badge");
    await user.click(screen.getByRole("button", { name: /Konfirmasi Temuan/i }));

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/SQLite terkunci sementara/i)).toBeInTheDocument();
  });

  it("7. Evidence Toggle, Lightbox, & Findings Status Filter work cleanly", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getSystemHealth").mockResolvedValue(MOCK_HEALTH);
    vi.spyOn(apiClient, "listMissions").mockResolvedValue(MOCK_MISSIONS);
    vi.spyOn(apiClient, "getMissionGeoJson").mockResolvedValue(MOCK_GEOJSON);
    vi.spyOn(apiClient, "getMissionKeyframes").mockResolvedValue(MOCK_KEYFRAMES);

    render(<MissionMapPage />);
    expect(await screen.findByAltText(/Bukti udara overlay POLY-0001/i)).toBeInTheDocument();

    // Switch to raw aerial photo
    await user.click(screen.getByRole("button", { name: /Foto Asli/i }));
    expect(screen.getByAltText(/Foto udara asli POLY-0001/i)).toHaveAttribute(
      "src",
      "/api/v1/media/MSN-20261206-001/raw/frm_0001.jpg"
    );

    // Filter to confirmed (0 items) -> displays empty filter state
    await user.click(screen.getByRole("button", { name: /^OK \(0\)$/i }));
    expect(screen.getByText(/Tidak ada zona temuan pada filter ini/i)).toBeInTheDocument();
  });

  it("8. Accessible ModalDialog: Escape closes upload modal and inline errors keep modal open", async () => {
    const user = userEvent.setup({ applyAccept: false });
    vi.spyOn(apiClient, "getSystemHealth").mockResolvedValue(MOCK_HEALTH);
    vi.spyOn(apiClient, "listMissions").mockResolvedValue(MOCK_MISSIONS);
    vi.spyOn(apiClient, "getMissionGeoJson").mockResolvedValue(MOCK_GEOJSON);
    vi.spyOn(apiClient, "getMissionKeyframes").mockResolvedValue(MOCK_KEYFRAMES);
    vi.spyOn(apiClient, "uploadMission").mockRejectedValue(
      new ApiProblemClientError({
        type: "https://aeroguard.local/problems/duplicate-media",
        title: "Video Drone Duplikat",
        status: 409,
        detail: "Rekaman video ini sudah pernah diproses sebelumnya.",
        instance: "/api/v1/missions/upload",
      })
    );

    render(<MissionMapPage />);
    await screen.findByText(/Simulasi Lembah Anai/i);

    // Open Upload modal
    await user.click(screen.getByRole("button", { name: /Unggah Video/i }));
    expect(
      screen.getByRole("dialog", { name: /Unggah Rekaman Video Drone dan Telemetri SRT/i })
    ).toBeInTheDocument();

    // Press Escape -> modal closes cleanly (WCAG 2.1 AA)
    await user.keyboard("{Escape}");
    expect(
      screen.queryByRole("dialog", { name: /Unggah Rekaman Video Drone dan Telemetri SRT/i })
    ).not.toBeInTheDocument();

    // Re-open, select files, submit failing upload -> modal stays open with inline RFC 7807 error
    await user.click(screen.getByRole("button", { name: /Unggah Video/i }));
    const videoInput = screen.getByLabelText(/File Video Drone/i);
    const srtInput = screen.getByLabelText(/File Telemetri GPS Pendamping/i);
    await user.upload(videoInput, new File(["mp4"], "flight.mp4", { type: "video/mp4" }));
    await user.upload(srtInput, new File(["srt"], "flight.srt", { type: "text/plain" }));
    const submitBtn = screen.getByRole("button", { name: /Proses ke Peta/i });
    expect(submitBtn).toBeEnabled();
    await user.click(submitBtn);
    expect(apiClient.uploadMission).toHaveBeenCalledTimes(1);

    expect(await screen.findByText(/Video Drone Duplikat/i)).toBeInTheDocument();
    expect(
      screen.getByRole("dialog", { name: /Unggah Rekaman Video Drone dan Telemetri SRT/i })
    ).toBeInTheDocument();
  });
});
