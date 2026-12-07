"""Deterministic synthetic DJI Mini 4 Pro video + .SRT generator for Lembah Anai, West Sumatra."""

from __future__ import annotations

import argparse
import math
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

# Default Lembah Anai corridor origin (West Sumatra, Indonesia)
# Elevation aligned with demo DEMNAS at (-0.4782, 100.3419) ~ 407.2 m MSL
DEFAULT_START_LAT = -0.478215
DEFAULT_START_LON = 100.341892
DEFAULT_REL_ALT_M = 70.0
DEFAULT_GROUND_ELEV_M = 407.2
DEFAULT_SPEED_MPS = 10.0
DEFAULT_HEADING_DEG = 35.0  # North-East along Batang Anai valley


def _format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _offset_latlon_meters(
    lat: float, lon: float, north_m: float, east_m: float
) -> tuple[float, float]:
    dlat = north_m / 111_320.0
    dlon = east_m / (111_320.0 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


def _render_synthetic_frame(
    frame_idx: int,
    width: int,
    height: int,
    rng: np.random.Generator,
    *,
    scenario: str = "galodo_event",
) -> np.ndarray:
    """Render a deterministic textured aerial BGR frame simulating Lembah Anai terrain."""
    # Forest canopy base (tropical dark green with deterministic fine texture)
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (38, 86, 46)  # BGR green canopy

    noise = rng.integers(-18, 19, size=(height, width, 3), dtype=np.int16)
    frame = np.clip(frame.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    shift = (frame_idx * 6) % max(1, width // 2)

    if scenario == "baseline":
        # Normal Batang Anai river channel (clear blue-teal water, no landslide yet)
        river_pts = np.array(
            [
                [int(width * 0.28) + shift // 4, 0],
                [int(width * 0.36) + shift // 4, 0],
                [int(width * 0.42) + shift // 4, height],
                [int(width * 0.32) + shift // 4, height],
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(frame, [river_pts], color=(165, 110, 35))
    else:
        # Muddy Galodo flood channel (warm ochre-brown in BGR so RGB=(205,145,35) separates cleanly from red clay)
        channel_pts = np.array(
            [
                [int(width * 0.20) + shift // 4, 0],
                [int(width * 0.42) + shift // 4, 0],
                [int(width * 0.50) + shift // 4, height],
                [int(width * 0.25) + shift // 4, height],
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(frame, [channel_pts], color=(35, 145, 205))

        # Landslide scar polygon (reddish clay soil in BGR)
        scar_center = (int(width * 0.72) - shift // 5, int(height * 0.45))
        cv2.ellipse(
            frame,
            scar_center,
            (width // 9, height // 6),
            angle=18,
            startAngle=0,
            endAngle=360,
            color=(44, 68, 168),
            thickness=-1,
        )

    # Asphalt corridor road intersecting flood/debris zone
    road_y = int(height * 0.62)
    cv2.line(frame, (0, road_y), (width, road_y - 25), color=(70, 72, 76), thickness=22)
    cv2.line(
        frame,
        (0, road_y),
        (width, road_y - 25),
        color=(210, 210, 210),
        thickness=2,
        lineType=cv2.LINE_AA,
    )

    # Crisp permanent valley landmarks (roofs, bridge piers, road markers) so multi-temporal
    # AKAZE/ORB homography aligns baseline (t0) and post-disaster (t1) flights realistically.
    landmark_boxes = [
        (0.06, 0.12, 0.14, 0.24, (185, 195, 205)),
        (0.08, 0.32, 0.15, 0.42, (165, 175, 185)),
        (0.05, 0.72, 0.14, 0.84, (195, 185, 170)),
        (0.18, 0.75, 0.25, 0.86, (175, 180, 190)),
        (0.56, 0.72, 0.65, 0.83, (190, 190, 180)),
        (0.72, 0.74, 0.80, 0.86, (175, 185, 195)),
        (0.84, 0.12, 0.94, 0.24, (185, 190, 200)),
        (0.86, 0.70, 0.95, 0.82, (180, 180, 190)),
    ]
    for x0f, y0f, x1f, y1f, col in landmark_boxes:
        p0 = (int(width * x0f), int(height * y0f))
        p1 = (int(width * x1f), int(height * y1f))
        cv2.rectangle(frame, p0, p1, color=col, thickness=-1)
        cv2.rectangle(frame, p0, p1, color=(25, 25, 25), thickness=2)
        # Roof ridge line for crisp corner keypoints
        mid_y = (p0[1] + p1[1]) // 2
        cv2.line(frame, (p0[0], mid_y), (p1[0], mid_y), color=(60, 60, 65), thickness=1)

    # Permanent road kilometer markers & bridge posts along road corridor
    for k in range(1, 10):
        px = int(width * k / 10.0)
        py = int(road_y - (25.0 * k / 10.0))
        cv2.circle(frame, (px, py - 14), 4, (235, 235, 235), -1)
        cv2.circle(frame, (px, py - 14), 4, (20, 20, 20), 1)
        cv2.circle(frame, (px, py + 14), 4, (235, 235, 235), -1)
        cv2.circle(frame, (px, py + 14), 4, (20, 20, 20), 1)
    return frame


def generate_synthetic_lembah_anai_mission(
    output_dir: Path | str,
    *,
    stem: str = "sample_lembah_anai",
    duration_sec: int = 10,
    fps: int = 5,
    width: int = 640,
    height: int = 360,
    start_lat: float = DEFAULT_START_LAT,
    start_lon: float = DEFAULT_START_LON,
    rel_alt_m: float = DEFAULT_REL_ALT_M,
    ground_elev_m: float = DEFAULT_GROUND_ELEV_M,
    speed_mps: float = DEFAULT_SPEED_MPS,
    heading_deg: float = DEFAULT_HEADING_DEG,
    seed: int = 42,
    scenario: str = "galodo_event",
) -> tuple[Path, Path]:
    """Generate a deterministic paired .mp4 video and DJI-formatted .srt file."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    video_path = out_dir / f"{stem}.mp4"
    srt_path = out_dir / f"{stem}.srt"

    total_frames = max(1, int(duration_sec * fps))
    frame_dt = 1.0 / float(fps)
    diff_ms = int(round(frame_dt * 1000.0))

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, float(fps), (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Failed to open OpenCV VideoWriter for '{video_path}'.")

    rng = np.random.default_rng(seed)
    start_clock = datetime(2026, 8, 12, 9, 14, 22, 104000)
    heading_rad = math.radians(heading_deg)
    srt_blocks: list[str] = []

    try:
        for idx in range(total_frames):
            frame = _render_synthetic_frame(idx, width, height, rng, scenario=scenario)
            writer.write(frame)

            t_start = idx * frame_dt
            t_end = t_start + frame_dt
            dist_m = speed_mps * t_start
            north_m = dist_m * math.cos(heading_rad)
            east_m = dist_m * math.sin(heading_rad)
            lat, lon = _offset_latlon_meters(start_lat, start_lon, north_m, east_m)

            # Gentle realistic altitude variation (+/- 0.3 m)
            cur_rel_alt = rel_alt_m + 0.3 * math.sin(t_start * 0.6)
            cur_abs_alt = ground_elev_m + cur_rel_alt
            clock_str = (start_clock + timedelta(seconds=t_start)).strftime(
                "%Y-%m-%d %H:%M:%S.%f"
            )[:-3]

            block = (
                f"{idx + 1}\n"
                f"{_format_srt_timestamp(t_start)} --> {_format_srt_timestamp(t_end)}\n"
                f'<font size="28">FrameCnt: {idx + 1}, DiffTime: {diff_ms}ms\n'
                f"{clock_str}\n"
                f"[iso: 100] [shutter: 1/500.0] [fnum: 1.7] [ev: 0] [color_md: default]\n"
                f"[latitude: {lat:.6f}] [longitude: {lon:.6f}] "
                f"[rel_alt: {cur_rel_alt:.3f} abs_alt: {cur_abs_alt:.3f}] </font>\n"
            )
            srt_blocks.append(block)
    finally:
        writer.release()

    srt_path.write_text("\n".join(srt_blocks), encoding="utf-8")
    return video_path, srt_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic Lembah Anai DJI drone video + .SRT telemetry."
    )
    parser.add_argument("--output-dir", type=Path, default=Path("data/incoming"))
    parser.add_argument("--stem", type=str, default="sample_lembah_anai")
    parser.add_argument("--duration", type=int, default=10)
    parser.add_argument("--fps", type=int, default=5)
    args = parser.parse_args()

    video_path, srt_path = generate_synthetic_lembah_anai_mission(
        output_dir=args.output_dir,
        stem=args.stem,
        duration_sec=args.duration,
        fps=args.fps,
    )
    print(f"Generated video: {video_path}")
    print(f"Generated SRT:   {srt_path}")


if __name__ == "__main__":
    main()
