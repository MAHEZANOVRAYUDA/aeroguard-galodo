import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BeforeAfterPage } from "../pages/BeforeAfterPage";
import { apiClient } from "../shared/api/client";
import type { MissionSummary } from "../entities/mission/types";

const MOCK_MISSIONS: MissionSummary[] = [
  {
    mission_id: "MSN-NEW-01",
    name: "Survey Terbaru",
    location_name: "Koridor Lembah Anai",
    flight_mode: "nadir",
    recorded_at: "2026-12-06T09:00:00Z",
    ingested_at: "2026-12-06T09:05:00Z",
    status: "COMPLETED",
    total_flood_m2: 120.5,
    total_landslide_m2: 45.0,
    blocked_roads_count: 1,
    baseline_mission_id: "MSN-BASE-00",
  },
  {
    mission_id: "MSN-BASE-00",
    name: "Survey Baseline",
    location_name: "Koridor Lembah Anai",
    flight_mode: "nadir",
    recorded_at: "2026-11-01T09:00:00Z",
    ingested_at: "2026-11-01T09:05:00Z",
    status: "COMPLETED",
    total_flood_m2: 20.0,
    total_landslide_m2: 0.0,
    blocked_roads_count: 0,
    baseline_mission_id: null,
  },
];

describe("BeforeAfterPage (Task 15)", () => {
  it("renders aligned swipe slider, delta badge, and updates split percentage", async () => {
    vi.spyOn(apiClient, "getMissionChanges").mockResolvedValueOnce({
      mission_id: "MSN-NEW-01",
      baseline_mission_id: "MSN-BASE-00",
      total_pairs: 1,
      aligned_pairs: 1,
      pairs: [
        {
          baseline_frame_id: "FRM-001",
          current_frame_id: "FRM-101",
          distance_m: 4.2,
          alignment_status: "ALIGNED",
          detector_used: "ORB",
          inliers: 42,
          before_img_url: "/api/v1/media/MSN-BASE-00/overlay/f1.jpg",
          after_img_url: "/api/v1/media/MSN-NEW-01/overlay/f1.jpg",
          deltas: [
            {
              change_type: "NEW_LANDSLIDE",
              pixel_count: 850,
              area_m2: 145.6,
              area_ratio: 0.012,
              bbox_xywh: [10, 20, 30, 30],
            },
          ],
        },
      ],
    });

    const { rerender } = render(
      <BeforeAfterPage missions={MOCK_MISSIONS} currentMissionId="MSN-NEW-01" />
    );

    await waitFor(() => {
      expect(screen.getByText(/ALIGNED \(42 inliers\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Longsor Baru/i)).toBeInTheDocument();
    expect(screen.getByText(/\+145,6 m²/i)).toBeInTheDocument();

    // Simulate 15s polling passing a fresh missions array reference: baselineId must NOT reset
    const select = screen.getByLabelText(/Misi Baseline/i) as HTMLSelectElement;
    expect(select.value).toBe("MSN-BASE-00");
    rerender(<BeforeAfterPage missions={[...MOCK_MISSIONS]} currentMissionId="MSN-NEW-01" />);
    expect(select.value).toBe("MSN-BASE-00");

    const slider = screen.getByRole("slider", { name: /Geser perbandingan Before-After/i });
    fireEvent.change(slider, { target: { value: "75" } });
    expect(screen.getByText("75%")).toBeInTheDocument();
  });

  it("retries API fetch when clicking 'Coba Lagi' after an RFC 7807 error", async () => {
    const spy = vi
      .spyOn(apiClient, "getMissionChanges")
      .mockRejectedValueOnce(new Error("Temporary error"))
      .mockResolvedValueOnce({
        mission_id: "MSN-NEW-01",
        baseline_mission_id: "MSN-BASE-00",
        total_pairs: 1,
        aligned_pairs: 1,
        pairs: [
          {
            baseline_frame_id: "FRM-001",
            current_frame_id: "FRM-101",
            distance_m: 3.1,
            alignment_status: "ALIGNED",
            detector_used: "AKAZE",
            inliers: 55,
            before_img_url: "/api/v1/media/MSN-BASE-00/overlay/f1.jpg",
            after_img_url: "/api/v1/media/MSN-NEW-01/overlay/f1.jpg",
            deltas: [],
          },
        ],
      });

    render(<BeforeAfterPage missions={MOCK_MISSIONS} currentMissionId="MSN-NEW-01" />);

    const retryBtn = await screen.findByRole("button", { name: /Coba Lagi/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(screen.getByText(/ALIGNED \(55 inliers\)/i)).toBeInTheDocument();
    });
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("transitions safely from 1 mission to 2 missions without React hooks violation", async () => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, "getMissionChanges").mockResolvedValue({
      mission_id: "MSN-NEW-01",
      baseline_mission_id: "MSN-BASE-00",
      total_pairs: 1,
      aligned_pairs: 1,
      pairs: [
        {
          baseline_frame_id: "FRM-001",
          current_frame_id: "FRM-101",
          distance_m: 1.2,
          alignment_status: "ALIGNED",
          detector_used: "AKAZE",
          inliers: 40,
          before_img_url: "/api/v1/media/MSN-BASE-00/overlay/f1.jpg",
          after_img_url: "/api/v1/media/MSN-NEW-01/overlay/f1.jpg",
          deltas: [],
        },
      ],
    });

    const { rerender } = render(
      <BeforeAfterPage missions={[MOCK_MISSIONS[0]]} currentMissionId="MSN-NEW-01" />
    );
    expect(screen.getByText(/Dibutuhkan minimal 2 misi berbeda/i)).toBeInTheDocument();

    rerender(<BeforeAfterPage missions={MOCK_MISSIONS} currentMissionId="MSN-NEW-01" />);
    await waitFor(() => {
      expect(screen.getByText(/ALIGNED \(40 inliers\)/i)).toBeInTheDocument();
    });
  });
});
