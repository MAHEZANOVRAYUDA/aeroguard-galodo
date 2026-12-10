"""100% Offline Disaster Situation Report (Sitrep) PDF generator using ReportLab."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from edge.domain.entities import HazardPolygon, Keyframe, Mission
from edge.domain.georef import DEFAULT_DISCLAIMER, consolidate_hazard_polygons

WIB_TZ = timezone(timedelta(hours=7))

HAZARD_LABELS_ID: dict[str, str] = {
    "flood_galodo": "Banjir / Galodo",
    "landslide_scar": "Tanah Longsor",
    "debris_blocked_road": "Debris / Jalan Terblokir",
    "affected_structure": "Bangunan Terdampak",
    "normal_water": "Air Normal",
    "background": "Lahan Aman",
}

REVIEW_LABELS_ID: dict[str, str] = {
    "pending": "Menunggu",
    "confirmed": "Terkonfirmasi",
    "rejected": "Ditolak",
}


def _format_wib(iso_str: str | None) -> str:
    if not iso_str:
        return "-"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(WIB_TZ).strftime("%d/%m/%Y %H:%M WIB")
    except Exception:
        return iso_str[:19]


def _short_zone_id(poly_id: str) -> str:
    # Convert verbose 'POLY-MSN-20261206172254-0EDF72-FRM-0002-0002' -> 'ZONA-F02-0002'
    parts = poly_id.split("-")
    if len(parts) >= 3:
        return f"ZONA-{parts[-2]}-{parts[-1]}"
    return poly_id


def generate_mission_sitrep_pdf(
    mission: Mission,
    polygons: Sequence[HazardPolygon],
    *,
    keyframes: Sequence[Keyframe] = (),
    model_version: str = "unknown",
    temperature: float = 1.0,
    is_mvp_stub: bool = False,
    camera_calibrated: bool = False,
) -> bytes:
    """Render an offline A4 Situation Report (Sitrep) PDF for BPBD / Posko Lapangan."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title=f"Sitrep AEROGUARD-GALODO {mission.mission_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SitrepTitle",
        parent=styles["Heading1"],
        fontSize=14,
        leading=17,
        textColor=colors.HexColor("#0F766E"),
        spaceAfter=3,
    )
    subtitle_style = ParagraphStyle(
        "SitrepSubtitle",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "SitrepSection",
        parent=styles["Heading2"],
        fontSize=10.5,
        leading=13,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=10,
        spaceAfter=5,
    )
    disclaimer_style = ParagraphStyle(
        "SitrepDisclaimer",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#9A3412"),
        backColor=colors.HexColor("#FFEDD5"),
        borderPadding=6,
    )
    cell_style = ParagraphStyle(
        "SitrepCell",
        parent=styles["Normal"],
        fontSize=7.8,
        leading=10,
        textColor=colors.HexColor("#0F172A"),
        wordWrap="CJK",
    )
    cell_bold = ParagraphStyle(
        "SitrepCellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )
    header_cell = ParagraphStyle(
        "SitrepHeaderCell",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )

    p_cell = lambda text: Paragraph(xml_escape(str(text)), cell_style)
    p_bold = lambda text: Paragraph(xml_escape(str(text)), cell_bold)
    p_head = lambda text: Paragraph(xml_escape(str(text)), header_cell)

    now_wib = datetime.now(WIB_TZ).strftime("%d/%m/%Y %H:%M WIB")
    zones = consolidate_hazard_polygons(polygons)
    confirmed_cnt = sum(1 for z in zones if z.review_status == "confirmed")
    rejected_cnt = sum(1 for z in zones if z.review_status == "rejected")
    pending_cnt = len(zones) - confirmed_cnt - rejected_cnt

    provenance_notes = []
    if is_mvp_stub:
        provenance_notes.append("MODEL AKTIF MASIH MVP STUB (BELUM TERLATIH) — HANYA UNTUK UJI SISTEM")
    if not camera_calibrated:
        provenance_notes.append("Parameter kamera nominal (belum kalibrasi papan catur fisik)")
    extra_notice = f" | {' ; '.join(provenance_notes)}" if provenance_notes else ""

    story = [
        Paragraph("LAPORAN SITUASI KEBENCANAAN (SITREP) — AEROGUARD-GALODO", title_style),
        Paragraph(
            f"Sistem Pemetaan Cepat UAV Edge-AI Offline Sumatera Barat | Dicetak: {now_wib}",
            subtitle_style,
        ),
        Paragraph(
            f"<b>PERHATIAN:</b> {xml_escape(DEFAULT_DISCLAIMER)}{xml_escape(extra_notice)}.",
            disclaimer_style,
        ),
        Spacer(1, 8),
        Paragraph("1. Identitas & Ringkasan Misi Survei", section_style),
    ]

    model_label = f"{model_version} (T={temperature:.2f}{', STUB' if is_mvp_stub else ''})"
    cam_label = "Terkalibrasi Fisik" if camera_calibrated else "Nominal DJI (Belum Kalibrasi)"

    meta_table_data = [
        [p_bold("ID Misi"), p_cell(mission.mission_id), p_bold("Status Misi"), p_cell(mission.status)],
        [p_bold("Lokasi Survei"), p_cell(mission.location_name), p_bold("Mode Terbang"), p_cell(mission.flight_mode.upper())],
        [p_bold("Waktu Rekam"), p_cell(_format_wib(mission.recorded_at)), p_bold("Waktu Ingest"), p_cell(_format_wib(mission.ingested_at))],
        [p_bold("Versi Model AI"), p_cell(model_label), p_bold("Kalibrasi Kamera"), p_cell(cam_label)],
        [
            p_bold("Luas Banjir / Galodo"),
            p_cell(f"{mission.total_flood_m2:,.1f} m² ({mission.total_flood_m2 / 10000:.2f} Ha)"),
            p_bold("Luas Longsor"),
            p_cell(f"{mission.total_landslide_m2:,.1f} m² ({mission.total_landslide_m2 / 10000:.2f} Ha)"),
        ],
        [
            p_bold("Ruas Jalan Terdampak"),
            p_cell(f"{mission.blocked_roads_count} ruas"),
            p_bold("Verifikasi Zona"),
            p_cell(f"{confirmed_cnt} Terkonfirmasi · {pending_cnt} Menunggu · {rejected_cnt} Ditolak"),
        ],
    ]
    meta_table = Table(meta_table_data, colWidths=[3.4 * cm, 5.5 * cm, 3.4 * cm, 5.5 * cm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 10))

    # Section 2: Deduplicated Affected Roads
    story.append(Paragraph("2. Daftar Ruas Jalan Terdampak / Terblokir", section_style))
    road_zones = [z for z in zones if z.intersects_road and z.review_status != "rejected"]
    if road_zones:
        road_summary: dict[str, dict[str, object]] = {}
        for z in road_zones:
            rname = z.road_name or "Jalan Lokal Tanpa Nama"
            entry = road_summary.setdefault(
                rname,
                {
                    "classes": set(),
                    "area_m2": 0.0,
                    "lat": z.centroid_lat,
                    "lon": z.centroid_lon,
                    "zone_id": _short_zone_id(z.poly_id),
                },
            )
            entry["classes"].add(HAZARD_LABELS_ID.get(z.hazard_class, z.hazard_class))  # type: ignore[attr-defined]
            entry["area_m2"] = float(entry["area_m2"]) + z.area_m2  # type: ignore[arg-type]

        road_rows = [
            [p_head("Zona Utama"), p_head("Nama Ruas Jalan"), p_head("Jenis Bahaya"), p_head("Luas (m²)"), p_head("Koordinat")]
        ]
        for rname, info in list(road_summary.items())[:20]:
            classes_str = ", ".join(sorted(info["classes"]))  # type: ignore[arg-type]
            road_rows.append(
                [
                    p_cell(info["zone_id"]),
                    p_cell(rname),
                    p_cell(classes_str),
                    p_cell(f"{float(info['area_m2']):,.1f}"),
                    p_cell(f"{float(info['lat']):.5f}, {float(info['lon']):.5f}"),
                ]
            )
        road_table = Table(road_rows, colWidths=[2.6 * cm, 5.4 * cm, 4.0 * cm, 2.1 * cm, 3.7 * cm])
        road_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(road_table)
    else:
        story.append(
            Paragraph(
                "Tidak terdeteksi perpotongan zona bahaya dengan jaringan jalan OSM pada misi ini.",
                styles["Normal"],
            )
        )

    story.append(Spacer(1, 10))

    # Section 3: Consolidated Hazard Zones
    story.append(Paragraph("3. Rincian Zona Bahaya Terkonsolidasi (Prioritas Tertinggi)", section_style))
    if zones:
        poly_rows = [
            [
                p_head("Kode Zona"),
                p_head("Kelas Bahaya"),
                p_head("Luas (m²)"),
                p_head("Keyakinan"),
                p_head("Status"),
                p_head("Koordinat (Lat, Lon)"),
            ]
        ]
        for z in zones[:25]:
            poly_rows.append(
                [
                    p_cell(_short_zone_id(z.poly_id)),
                    p_cell(HAZARD_LABELS_ID.get(z.hazard_class, z.hazard_class)),
                    p_cell(f"{z.area_m2:,.1f}"),
                    p_cell(f"{z.confidence_cal * 100:.0f}%"),
                    p_cell(REVIEW_LABELS_ID.get(z.review_status, z.review_status)),
                    p_cell(f"{z.centroid_lat:.5f}, {z.centroid_lon:.5f}"),
                ]
            )
        poly_table = Table(poly_rows, colWidths=[2.7 * cm, 3.8 * cm, 2.2 * cm, 2.0 * cm, 2.8 * cm, 4.3 * cm])
        poly_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(poly_table)
    else:
        story.append(Paragraph("Tidak ada zona bahaya yang terdeteksi pada misi ini.", styles["Normal"]))

    # Section 4: Embedded aerial overlay evidence thumbnails (up to 2 keyframes)
    valid_evidence = [
        kf
        for kf in keyframes
        if kf.overlay_img_path and Path(kf.overlay_img_path).exists()
    ][:2]
    if valid_evidence:
        story.append(Spacer(1, 10))
        story.append(Paragraph("4. Bukti Visual Udara (Overlay Segmentasi AI)", section_style))
        img_cells = []
        cap_cells = []
        for kf in valid_evidence:
            try:
                img_cells.append(Image(str(kf.overlay_img_path), width=8.4 * cm, height=4.7 * cm))
                frame_short = kf.frame_id.split("-")[-1] if "-" in kf.frame_id else kf.frame_id
                cap_cells.append(
                    Paragraph(
                        xml_escape(
                            f"Frame #{frame_short} | {kf.lat:.5f}, {kf.lon:.5f} | AGL {kf.alt_agl:.1f} m"
                        ),
                        subtitle_style,
                    )
                )
            except Exception:
                continue
        if img_cells:
            ev_table = Table([img_cells, cap_cells], colWidths=[8.8 * cm] * len(img_cells))
            ev_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 3)]))
            story.append(ev_table)

    doc.build(story)
    return buffer.getvalue()
