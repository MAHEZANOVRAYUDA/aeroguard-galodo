"""100% Offline Disaster Situation Report (Sitrep) PDF generator using ReportLab."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from edge.domain.entities import HazardPolygon, Mission
from edge.domain.georef import DEFAULT_DISCLAIMER


def generate_mission_sitrep_pdf(
    mission: Mission,
    polygons: Sequence[HazardPolygon],
) -> bytes:
    """Render an offline A4 Situation Report (Sitrep) PDF for BPBD / Posko Lapangan."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Sitrep AEROGUARD-GALODO {mission.mission_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SitrepTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0F766E"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SitrepSubtitle",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "SitrepSection",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=10,
        spaceAfter=6,
    )
    disclaimer_style = ParagraphStyle(
        "SitrepDisclaimer",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#9A3412"),
        backColor=colors.HexColor("#FFEDD5"),
        borderPadding=6,
    )

    story = [
        Paragraph("LAPORAN SITUASI KEBENCANAAN (SITREP) — AEROGUARD-GALODO", title_style),
        Paragraph(
            f"Sistem Pemetaan Cepat UAV Edge-AI Offline Sumatera Barat | Dicetak: "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            subtitle_style,
        ),
        Paragraph(f"<b>PERHATIAN:</b> {DEFAULT_DISCLAIMER}.", disclaimer_style),
        Spacer(1, 10),
        Paragraph("1. Identitas & Ringkasan Misi Survei", section_style),
    ]

    meta_table_data = [
        ["ID Misi", mission.mission_id, "Status Misi", mission.status],
        ["Lokasi Survei", mission.location_name[:60], "Mode Terbang", mission.flight_mode.upper()],
        ["Waktu Rekam", mission.recorded_at, "Waktu Ingest", mission.ingested_at],
        [
            "Luas Banjir / Galodo",
            f"{mission.total_flood_m2:,.1f} m²",
            "Luas Longsor",
            f"{mission.total_landslide_m2:,.1f} m²",
        ],
        [
            "Ruas Jalan Terputus",
            f"{mission.blocked_roads_count} titik",
            "Total Poligon Bahaya",
            f"{len(polygons)} poligon",
        ],
    ]
    meta_table = Table(meta_table_data, colWidths=[3.6 * cm, 5.2 * cm, 3.6 * cm, 5.0 * cm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 10))

    # Section 2: Affected Roads
    story.append(Paragraph("2. Daftar Ruas Jalan Terdampak / Terblokir", section_style))
    road_polys = [p for p in polygons if p.intersects_road]
    if road_polys:
        road_rows = [["ID Poligon", "Nama Ruas Jalan", "Kelas Bahaya", "Luas (m²)", "Koordinat (Lat, Lon)"]]
        for p in road_polys[:20]:
            road_rows.append(
                [
                    p.poly_id,
                    (p.road_name or "Jalan Lokal")[:34],
                    p.hazard_class,
                    f"{p.area_m2:,.1f}",
                    f"{p.centroid_lat:.5f}, {p.centroid_lon:.5f}",
                ]
            )
        road_table = Table(road_rows, colWidths=[2.8 * cm, 5.2 * cm, 3.4 * cm, 2.2 * cm, 3.8 * cm])
        road_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(road_table)
    else:
        story.append(
            Paragraph(
                "Tidak terdeteksi perpotongan poligon bahaya dengan jaringan jalan OSM pada misi ini.",
                styles["Normal"],
            )
        )

    story.append(Spacer(1, 10))

    # Section 3: Top Hazard Polygons
    story.append(Paragraph("3. Rincian Temuan Poligon Bahaya (Terbesar)", section_style))
    poly_rows = [["ID Poligon", "Kelas Bahaya", "Luas (m²)", "Conf.", "Status Review", "Koordinat"]]
    for p in list(polygons)[:25]:
        poly_rows.append(
            [
                p.poly_id,
                p.hazard_class,
                f"{p.area_m2:,.1f}",
                f"{p.confidence_cal * 100:.0f}%",
                p.review_status.upper(),
                f"{p.centroid_lat:.5f}, {p.centroid_lon:.5f}",
            ]
        )
    poly_table = Table(poly_rows, colWidths=[2.8 * cm, 3.6 * cm, 2.2 * cm, 1.6 * cm, 2.8 * cm, 4.4 * cm])
    poly_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(poly_table)

    doc.build(story)
    return buffer.getvalue()
