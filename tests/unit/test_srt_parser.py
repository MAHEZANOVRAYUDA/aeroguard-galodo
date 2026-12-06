"""Unit tests for Task 2: DJI .SRT Telemetry Parser & Synthetic Sumbar Video/SRT Generator."""

from __future__ import annotations

from pathlib import Path

import pytest

from edge.adapters.srt_parser import (
    SrtTelemetryPoint,
    compute_heading_deg,
    haversine_distance_m,
    interpolate_telemetry_at,
    parse_srt_file,
    parse_srt_text,
)
from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission

SAMPLE_DJI_MINI4_SRT = """1
00:00:00,000 --> 00:00:00,033
<font size="28">FrameCnt: 1, DiffTime: 33ms
2026-08-12 09:14:22.104
[iso: 100] [shutter: 1/500.0] [fnum: 1.7] [ev: 0] [color_md: default]
[latitude: -0.478215] [longitude: 100.341892] [rel_alt: 70.200 abs_alt: 412.500] </font>

2
00:00:01,000 --> 00:00:01,033
<font size="28">FrameCnt: 31, DiffTime: 33ms
2026-08-12 09:14:23.104
[iso: 100] [shutter: 1/500.0] [fnum: 1.7]
[latitude: -0.478125] [longitude: 100.341892] [rel_alt: 70.500 abs_alt: 412.800] </font>

3
00:00:02,000 --> 00:00:02,033
<font size="28">FrameCnt: 61, DiffTime: 33ms
2026-08-12 09:14:24.104
[latitude: -0.478125] [longitude: 100.341982] [rel_alt: 71.000] </font>
"""

CORRUPT_AND_VARIANT_SRT = """1
00:00:00,000 --> 00:00:00,500
<font size="28">FrameCnt: 1
CORRUPTED PAYLOAD WITHOUT GPS
</font>

2
00:00:01,000 --> 00:00:01,500
<font size="28">FrameCnt: 30
[latitude: not_a_number] [longitude: 100.341892] [rel_alt: 70.0]
</font>

3
00:00:02,500 --> 00:00:03,000
FrameCnt: 75
[latitude: -0.478200] [longtitude: 100.342000] [altitude: 68.500]

GARBAGE BLOCK
no timestamp here
"""


class TestHeadingAndDistanceMath:
    def test_cardinal_headings_match_compass_azimuth(self) -> None:
        origin_lat, origin_lon = -0.478215, 100.341892
        delta = 0.001

        assert compute_heading_deg(origin_lat, origin_lon, origin_lat + delta, origin_lon) == pytest.approx(
            0.0, abs=0.2
        )
        assert compute_heading_deg(origin_lat, origin_lon, origin_lat, origin_lon + delta) == pytest.approx(
            90.0, abs=0.2
        )
        assert compute_heading_deg(origin_lat, origin_lon, origin_lat - delta, origin_lon) == pytest.approx(
            180.0, abs=0.2
        )
        assert compute_heading_deg(origin_lat, origin_lon, origin_lat, origin_lon - delta) == pytest.approx(
            270.0, abs=0.2
        )

    def test_haversine_distance_one_arcsecond_approx_31m(self) -> None:
        dist = haversine_distance_m(-0.478215, 100.341892, -0.478215 + (1.0 / 3600.0), 100.341892)
        assert 30.0 <= dist <= 31.5


class TestDjiSrtParser:
    def test_parses_standard_dji_mini_4_pro_blocks_accurately(self) -> None:
        points = parse_srt_text(SAMPLE_DJI_MINI4_SRT)

        assert len(points) == 3
        first, second, third = points

        assert isinstance(first, SrtTelemetryPoint)
        assert first.frame_cnt == 1
        assert first.timestamp_sec == pytest.approx(0.0)
        assert first.lat == pytest.approx(-0.478215)
        assert first.lon == pytest.approx(100.341892)
        assert first.rel_alt == pytest.approx(70.2)
        assert first.abs_alt == pytest.approx(412.5)
        assert first.iso == 100
        assert first.shutter == "1/500.0"

        # Moving due North from point 1 -> point 2
        assert first.heading_deg == pytest.approx(0.0, abs=0.5)
        # Moving due East from point 2 -> point 3
        assert second.heading_deg == pytest.approx(90.0, abs=0.5)
        # Last point carries forward last valid heading
        assert third.heading_deg == pytest.approx(90.0, abs=0.5)
        # Third block has rel_alt only (abs_alt missing -> None)
        assert third.rel_alt == pytest.approx(71.0)
        assert third.abs_alt is None

    def test_safely_skips_corrupt_blocks_and_handles_dji_typo_variants(self) -> None:
        points = parse_srt_text(CORRUPT_AND_VARIANT_SRT)

        assert len(points) == 1
        pt = points[0]
        assert pt.frame_cnt == 75
        assert pt.timestamp_sec == pytest.approx(2.5)
        assert pt.lat == pytest.approx(-0.478200)
        assert pt.lon == pytest.approx(100.342000)
        assert pt.rel_alt == pytest.approx(68.5)
        assert pt.abs_alt is None

    def test_interpolates_telemetry_at_intermediate_timestamp(self) -> None:
        points = parse_srt_text(SAMPLE_DJI_MINI4_SRT)
        mid = interpolate_telemetry_at(points, timestamp_sec=0.5)

        assert mid is not None
        assert mid.lat == pytest.approx((-0.478215 + -0.478125) / 2.0, abs=1e-6)
        assert mid.lon == pytest.approx(100.341892, abs=1e-6)
        assert mid.rel_alt == pytest.approx(70.35, abs=1e-3)


class TestSyntheticSumbarGenerator:
    def test_generates_deterministic_lembah_anai_mp4_and_roundtrip_srt(
        self, tmp_path: Path
    ) -> None:
        video_path, srt_path = generate_synthetic_lembah_anai_mission(
            output_dir=tmp_path,
            stem="sample_lembah_anai",
            duration_sec=10,
            fps=5,
            width=640,
            height=360,
        )

        assert video_path.exists()
        assert video_path.stat().st_size > 1_000
        assert srt_path.exists()

        parsed = parse_srt_file(srt_path)
        assert len(parsed) == 50  # 10 sec * 5 fps
        # Verify coordinates lie in West Sumatra Lembah Anai corridor
        assert -0.55 <= parsed[0].lat <= -0.40
        assert 100.25 <= parsed[0].lon <= 100.45
        assert parsed[0].abs_alt is not None
        assert parsed[0].rel_alt == pytest.approx(70.0, abs=1.0)
        # Verify total flight distance covers > 80 meters across 10 seconds
        total_dist = haversine_distance_m(
            parsed[0].lat, parsed[0].lon, parsed[-1].lat, parsed[-1].lon
        )
        assert total_dist >= 80.0
