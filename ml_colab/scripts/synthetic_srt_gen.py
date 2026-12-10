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


def _multi_octave_noise(
    height: int, width: int, rng: np.random.Generator
) -> np.ndarray:
    """Generate smooth multi-scale fractal terrain elevation/canopy texture in [-1, 1]."""
    acc = np.zeros((height, width), dtype=np.float32)
    weights = ((8, 0.45), (24, 0.30), (64, 0.17), (160, 0.08))
    for grid, w in weights:
        gh = max(2, grid)
        gw = max(2, int(grid * width / max(height, 1)))
        coarse = rng.uniform(-1.0, 1.0, size=(gh, gw)).astype(np.float32)
        up = cv2.resize(coarse, (width, height), interpolation=cv2.INTER_CUBIC)
        acc += up * w
    return np.clip(acc, -1.0, 1.0)


def _render_synthetic_frame(
    frame_idx: int,
    width: int,
    height: int,
    rng: np.random.Generator,
    *,
    scenario: str = "galodo_event",
) -> np.ndarray:
    """Render a realistic procedural nadir aerial BGR frame of Lembah Anai tropical valley."""
    # Fixed terrain seed for persistent valley topography + subtle per-frame sensor grain
    terrain_rng = np.random.default_rng(20260511)
    canopy_field = _multi_octave_noise(height, width, terrain_rng)
    fine_canopy = _multi_octave_noise(height, width, terrain_rng)

    # Multi-toned tropical rainforest canopy with sunlit ridges & shaded valleys (BGR)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    slope_shade = 0.14 * np.sin((xx / max(width, 1)) * 4.5 + (yy / max(height, 1)) * 3.0)
    light = np.clip(1.0 + canopy_field * 0.35 + fine_canopy * 0.18 + slope_shade, 0.45, 1.45)

    frame = np.zeros((height, width, 3), dtype=np.float32)
    frame[:, :, 0] = 28.0 * light + 6.0 * (canopy_field > 0.25)   # B
    frame[:, :, 1] = 74.0 * light + 14.0 * np.maximum(0.0, canopy_field)  # G
    frame[:, :, 2] = 34.0 * light + 8.0 * np.maximum(0.0, fine_canopy)    # R

    # Subtle tree crown stippling for authentic aerial forestry texture
    crown_rng = np.random.default_rng(77123)
    for _ in range(180):
        cx = int(crown_rng.integers(0, width))
        cy = int(crown_rng.integers(0, height))
        rad = int(crown_rng.integers(5, 14))
        tone = float(crown_rng.uniform(0.75, 1.25))
        cv2.circle(
            frame,
            (cx, cy),
            rad,
            (26 * tone, 78 * tone, 36 * tone),
            -1,
            lineType=cv2.LINE_AA,
        )
    frame = cv2.GaussianBlur(frame, (3, 3), 0.7)

    shift = (frame_idx * 6) % max(1, width // 2)
    t_vals = np.linspace(0.0, 1.0, 28)
    meander = np.sin(t_vals * math.pi * 2.1) * (width * 0.032)

    if scenario == "baseline":
        # Winding Batang Anai clear river channel with rocky sandbars & water ripples
        left_x = width * 0.29 + shift * 0.25 + meander + t_vals * (width * 0.04)
        right_x = width * 0.36 + shift * 0.25 + meander + t_vals * (width * 0.05)
        ys = t_vals * height

        # Soft gravel riverbank border
        bank_poly = np.vstack(
            [
                np.column_stack([left_x - 8, ys]),
                np.column_stack([right_x[::-1] + 8, ys[::-1]]),
            ]
        ).astype(np.int32)
        bank_mask = np.zeros((height, width), dtype=np.uint8)
        cv2.fillPoly(bank_mask, [bank_poly], 255)
        bank_idx = bank_mask > 0
        frame[bank_idx, 0] = 88 + canopy_field[bank_idx] * 18
        frame[bank_idx, 1] = 104 + canopy_field[bank_idx] * 16
        frame[bank_idx, 2] = 98 + canopy_field[bank_idx] * 16

        river_poly = np.vstack(
            [
                np.column_stack([left_x, ys]),
                np.column_stack([right_x[::-1], ys[::-1]]),
            ]
        ).astype(np.int32)
        river_mask = np.zeros((height, width), dtype=np.uint8)
        cv2.fillPoly(river_mask, [river_poly], 255)
        r_idx = river_mask > 0
        ripple = fine_canopy[r_idx] * 16.0
        frame[r_idx, 0] = np.clip(152 + ripple, 110, 195)
        frame[r_idx, 1] = np.clip(104 + ripple * 0.8, 75, 145)
        frame[r_idx, 2] = np.clip(40 + ripple * 0.5, 22, 68)
    else:
        # Wide turbulent muddy Galodo flash-flood channel (warm ochre-brown RGB=(185..220, 115..148, 30..62))
        left_x = width * 0.20 + shift * 0.25 + meander * 1.25 + t_vals * (width * 0.04)
        right_x = width * 0.42 + shift * 0.25 + meander * 1.15 + t_vals * (width * 0.07)
        ys = t_vals * height
        flood_poly = np.vstack(
            [
                np.column_stack([left_x, ys]),
                np.column_stack([right_x[::-1], ys[::-1]]),
            ]
        ).astype(np.int32)
        flood_mask = np.zeros((height, width), dtype=np.uint8)
        cv2.fillPoly(flood_mask, [flood_poly], 255)
        f_idx = flood_mask > 0
        # Flow streaks along river axis
        flow_streak = np.sin(xx * 0.19 + canopy_field * 5.0) * 14.0 + fine_canopy * 16.0
        frame[f_idx, 0] = np.clip(42 + flow_streak[f_idx] * 0.55, 20, 72)    # B < 80
        frame[f_idx, 1] = np.clip(134 + flow_streak[f_idx] * 0.75, 92, 158)  # 70 < G < 165
        frame[f_idx, 2] = np.clip(198 + flow_streak[f_idx] * 0.85, 152, 232) # R > 120, R-G > 25

        # Organic jagged hillside landslide scar (reddish clay soil RGB=(165..215, 55..82, 32..62))
        sc_x = int(width * 0.72) - shift // 5
        sc_y = int(height * 0.45)
        angles = np.linspace(0, 2 * math.pi, 32, endpoint=False)
        scar_pts = []
        for idx_a, ang in enumerate(angles):
            jitter = 1.0 + 0.22 * math.sin(ang * 3.0 + 0.7) + 0.14 * math.cos(ang * 5.0 + idx_a * 0.3)
            rx = (width / 9.2) * jitter
            ry = (height / 5.8) * jitter
            px = int(sc_x + rx * math.cos(ang))
            py = int(sc_y + ry * math.sin(ang))
            scar_pts.append([px, py])
        scar_mask = np.zeros((height, width), dtype=np.uint8)
        cv2.fillPoly(scar_mask, [np.array(scar_pts, dtype=np.int32)], 255)
        s_idx = scar_mask > 0
        gully = canopy_field[s_idx] * 20.0 + fine_canopy[s_idx] * 14.0
        frame[s_idx, 0] = np.clip(46 + gully * 0.45, 22, 68)   # B < 75
        frame[s_idx, 1] = np.clip(70 + gully * 0.50, 42, 84)   # G < 90
        frame[s_idx, 2] = np.clip(178 + gully * 0.85, 145, 218) # R > 135, R-G > 60

    # Natural textured asphalt highway (Jalan Raya Lembah Anai) with soft gravel shoulder
    road_y = int(height * 0.62)
    road_pts = np.array(
        [
            [0, road_y - 12],
            [width, road_y - 37],
            [width, road_y - 13],
            [0, road_y + 12],
        ],
        dtype=np.int32,
    )
    shoulder_pts = np.array(
        [
            [0, road_y - 16],
            [width, road_y - 41],
            [width, road_y - 9],
            [0, road_y + 16],
        ],
        dtype=np.int32,
    )
    sh_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(sh_mask, [shoulder_pts], 255)
    sh_idx = sh_mask > 0
    frame[sh_idx, 0] = np.clip(frame[sh_idx, 0] * 0.55 + 42, 0, 255)
    frame[sh_idx, 1] = np.clip(frame[sh_idx, 1] * 0.55 + 46, 0, 255)
    frame[sh_idx, 2] = np.clip(frame[sh_idx, 2] * 0.55 + 48, 0, 255)

    rd_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(rd_mask, [road_pts], 255)
    rd_idx = rd_mask > 0
    asphalt_tex = fine_canopy[rd_idx] * 12.0
    frame[rd_idx, 0] = np.clip(68 + asphalt_tex, 42, 95)
    frame[rd_idx, 1] = np.clip(70 + asphalt_tex, 44, 98)
    frame[rd_idx, 2] = np.clip(73 + asphalt_tex, 46, 100)

    # Dashed center lane markings (realistic highway striping)
    for seg in range(0, 16):
        t0 = seg / 16.0
        t1 = (seg + 0.55) / 16.0
        p_start = (int(width * t0), int(road_y - 25.0 * t0))
        p_end = (int(width * t1), int(road_y - 25.0 * t1))
        cv2.line(frame, p_start, p_end, (182, 188, 194), 2, lineType=cv2.LINE_AA)

    # Realistic West Sumatra corrugated zinc roofs with soft drop shadow & courtyard
    # Preserves crisp permanent corner landmarks for AKAZE/ORB homography alignment
    landmark_boxes = [
        (0.06, 0.12, 0.14, 0.24, (192, 198, 204)),
        (0.08, 0.32, 0.15, 0.42, (178, 184, 190)),
        (0.05, 0.72, 0.14, 0.84, (198, 194, 188)),
        (0.18, 0.75, 0.25, 0.86, (184, 188, 194)),
        (0.56, 0.72, 0.65, 0.83, (194, 196, 190)),
        (0.72, 0.74, 0.80, 0.86, (182, 188, 196)),
        (0.84, 0.12, 0.94, 0.24, (190, 194, 200)),
        (0.86, 0.70, 0.95, 0.82, (186, 190, 196)),
    ]
    for x0f, y0f, x1f, y1f, col in landmark_boxes:
        x0, y0 = int(width * x0f), int(height * y0f)
        x1, y1 = int(width * x1f), int(height * y1f)
        # Soft ground shadow offset to south-east
        sh_x0, sh_y0 = min(width - 1, x0 + 4), min(height - 1, y0 + 4)
        sh_x1, sh_y1 = min(width, x1 + 4), min(height, y1 + 4)
        frame[sh_y0:sh_y1, sh_x0:sh_x1] *= 0.52

        # Two-slope pitched zinc roof (sunlit north half + slightly shaded south half)
        mid_y = (y0 + y1) // 2
        b_c, g_c, r_c = col
        frame[y0:mid_y, x0:x1, 0] = min(235, b_c + 8)
        frame[y0:mid_y, x0:x1, 1] = min(235, g_c + 8)
        frame[y0:mid_y, x0:x1, 2] = min(235, r_c + 8)
        frame[mid_y:y1, x0:x1, 0] = max(170, b_c - 12)
        frame[mid_y:y1, x0:x1, 1] = max(170, g_c - 12)
        frame[mid_y:y1, x0:x1, 2] = max(170, r_c - 12)

        # Subtle corrugated roof ribbing & ridge highlight (great natural keypoints for ORB/AKAZE)
        for rx in range(x0 + 3, x1, 4):
            frame[y0:y1, rx : rx + 1] *= 0.93
        cv2.line(frame, (x0, mid_y), (x1, mid_y), (225, 228, 232), 1, lineType=cv2.LINE_AA)
        cv2.rectangle(frame, (x0, y0), (x1, y1), (95, 100, 105), 1)

    # Subtle kilometer culvert markers along highway edge for homography stability
    for k in range(1, 10):
        px = int(width * k / 10.0)
        py = int(road_y - (25.0 * k / 10.0))
        cv2.rectangle(frame, (px - 2, py - 15), (px + 2, py - 11), (205, 208, 210), -1)
        cv2.rectangle(frame, (px - 2, py + 11), (px + 2, py + 15), (205, 208, 210), -1)

    # Fine camera sensor grain (keeps Laplacian sharpness high & realistic)
    sensor_noise = rng.integers(-6, 7, size=(height, width, 3), dtype=np.int16)
    out = np.clip(frame + sensor_noise, 0, 255).astype(np.uint8)
    return out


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
