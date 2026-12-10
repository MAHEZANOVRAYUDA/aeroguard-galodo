import { Download, FileJson, FileSpreadsheet } from "lucide-react";
import type { MissionSummary } from "../../entities/mission/types";
import { formatArea } from "../../shared/lib/formatters";

interface MissionMetricsBarProps {
  mission: MissionSummary;
  triageSummary: {
    totalZones: number;
    reviewed: number;
    pct: number;
    isHighAlert: boolean;
  };
  downloadingKey: "pdf" | "zip" | "geojson" | "csv" | null;
  onDownload: (kind: "pdf" | "zip" | "geojson" | "csv", missionId: string) => void;
}

export function MissionMetricsBar({
  mission,
  triageSummary,
  downloadingKey,
  onDownload,
}: MissionMetricsBarProps) {
  return (
    <>
      {/* Executive Triage Summary Banner */}
      <div
        className={`rounded-lg border p-2.5 text-xs ${
          triageSummary.isHighAlert
            ? "border-orange-500/40 bg-orange-500/10 text-orange-950 dark:text-orange-100"
            : "border-slate-200 bg-slate-50 text-slate-800 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200"
        }`}
      >
        <div className="flex items-center justify-between gap-2 font-semibold">
          <span>
            {triageSummary.isHighAlert
              ? "PRIORITAS TINGGI — Segera Verifikasi"
              : "RINGKASAN TRIASE MISI"}
          </span>
          <span className="tabular-nums text-xs opacity-90">
            {triageSummary.reviewed}/{triageSummary.totalZones} zona ({triageSummary.pct}%)
          </span>
        </div>
        <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-300/60 dark:bg-slate-800">
          <div
            className="h-full rounded-full bg-tealaction transition-all"
            style={{ width: `${triageSummary.pct}%` }}
          />
        </div>
      </div>

      {/* 3 Core Disaster Metrics (deduplicated UTM 47S area) */}
      <div className="grid grid-cols-3 gap-2">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
          <div className="text-xs font-medium text-slate-600 dark:text-slate-400">
            Banjir / Galodo
          </div>
          <div className="mt-1 text-sm font-semibold tabular-nums text-orange-700 dark:text-orange-400">
            {formatArea(mission.total_flood_m2)}
          </div>
          <div className="text-xs tabular-nums text-slate-600 dark:text-slate-400">
            {(mission.total_flood_m2 / 10_000).toFixed(2)} Ha
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
          <div className="text-xs font-medium text-slate-600 dark:text-slate-400">Longsor</div>
          <div className="mt-1 text-sm font-semibold tabular-nums text-red-700 dark:text-red-400">
            {formatArea(mission.total_landslide_m2)}
          </div>
          <div className="text-xs tabular-nums text-slate-600 dark:text-slate-400">
            {(mission.total_landslide_m2 / 10_000).toFixed(2)} Ha
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
          <div className="text-xs font-medium text-slate-600 dark:text-slate-400">Jalan Putus</div>
          <div className="mt-1 text-sm font-semibold tabular-nums text-purple-700 dark:text-purple-300">
            {mission.blocked_roads_count} ruas
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400">Overlay OSM</div>
        </div>
      </div>

      {/* Offline Sitrep PDF (Primary), Active Learning ZIP & GeoJSON Export */}
      <div className="space-y-1.5">
        <button
          type="button"
          disabled={downloadingKey !== null}
          onClick={() => onDownload("pdf", mission.mission_id)}
          className="inline-flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-md border border-tealaction bg-tealaction/10 px-3 py-2 text-xs font-semibold text-tealaction transition hover:bg-tealaction hover:text-white disabled:opacity-60 dark:text-teal-300 lg:min-h-[38px]"
        >
          <Download className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{downloadingKey === "pdf" ? "Menyiapkan PDF..." : "Unduh Sitrep PDF"}</span>
        </button>
        <div className="grid grid-cols-3 gap-1.5">
          <button
            type="button"
            disabled={downloadingKey !== null}
            onClick={() => onDownload("zip", mission.mission_id)}
            title="Ekspor paket Active Learning (CVAT / Label Studio ZIP)"
            className="inline-flex min-h-[44px] items-center justify-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-60 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800 lg:min-h-[38px]"
          >
            <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{downloadingKey === "zip" ? "ZIP..." : "ZIP AI"}</span>
          </button>
          <button
            type="button"
            disabled={downloadingKey !== null}
            onClick={() => onDownload("geojson", mission.mission_id)}
            title="Unduh file GeoJSON standar untuk QGIS / BPBD"
            className="inline-flex min-h-[44px] items-center justify-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-60 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800 lg:min-h-[38px]"
          >
            <FileJson className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{downloadingKey === "geojson" ? "..." : "GeoJSON"}</span>
          </button>
          <button
            type="button"
            disabled={downloadingKey !== null}
            onClick={() => onDownload("csv", mission.mission_id)}
            title="Unduh tabel metrik zona bahaya CSV untuk Excel / SPSS / Riset"
            className="inline-flex min-h-[44px] items-center justify-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-60 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800 lg:min-h-[38px]"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{downloadingKey === "csv" ? "..." : "CSV"}</span>
          </button>
        </div>
      </div>
    </>
  );
}
