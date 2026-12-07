import { useMemo, useState } from "react";
import {
  HAZARD_CLASSES,
  HAZARD_COLOR_MAP,
  type GeoJsonFeature,
  type ReviewStatus,
} from "../../entities/mission/types";

const LABEL_BY_CLASS: Record<string, string> = Object.fromEntries(
  HAZARD_CLASSES.map((c) => [c.key, c.shortLabel])
);

function formatArea(areaM2: number): string {
  return `${areaM2.toLocaleString("id-ID", { maximumFractionDigits: 1 })} m²`;
}

type StatusFilter = "all" | ReviewStatus;

interface PriorityFindingsListProps {
  features: GeoJsonFeature[];
  selectedFeatureId: string | null;
  getReviewStatus: (feature: GeoJsonFeature) => ReviewStatus;
  onSelectFeature: (polyId: string) => void;
}

export function PriorityFindingsList({
  features,
  selectedFeatureId,
  getReviewStatus,
  onSelectFeature,
}: PriorityFindingsListProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  const counts = useMemo(() => {
    let pending = 0;
    let confirmed = 0;
    let rejected = 0;
    for (const f of features) {
      const s = getReviewStatus(f);
      if (s === "confirmed") confirmed += 1;
      else if (s === "rejected") rejected += 1;
      else pending += 1;
    }
    return { all: features.length, pending, confirmed, rejected };
  }, [features, getReviewStatus]);

  const visibleFeatures = useMemo(() => {
    if (statusFilter === "all") return features;
    return features.filter((f) => getReviewStatus(f) === statusFilter);
  }, [features, statusFilter, getReviewStatus]);

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          Daftar Zona Prioritas ({visibleFeatures.length})
        </h2>
      </div>

      {/* Status Filter Pills */}
      <div
        role="group"
        aria-label="Filter status verifikasi temuan"
        className="mb-2.5 flex flex-wrap gap-1 text-[11px]"
      >
        {(
          [
            { id: "all", label: `Semua (${counts.all})` },
            { id: "pending", label: `Menunggu (${counts.pending})` },
            { id: "confirmed", label: `OK (${counts.confirmed})` },
            { id: "rejected", label: `Ditolak (${counts.rejected})` },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setStatusFilter(tab.id)}
            className={`rounded-md px-2 py-1 font-medium transition ${
              statusFilter === tab.id
                ? "bg-tealaction text-white"
                : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 dark:border-posko-border dark:bg-posko-bg dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {visibleFeatures.length === 0 ? (
        <p className="rounded-md border border-dashed border-slate-300 p-3 text-center text-xs text-slate-500 dark:border-posko-border dark:text-slate-400">
          Tidak ada zona temuan pada filter ini.
        </p>
      ) : (
        <ul className="space-y-1.5">
          {visibleFeatures.map((feat) => {
            const isSelected = feat.id === selectedFeatureId;
            const roadTitle = feat.properties.road_name ?? "Area lereng / lembah";
            const status = getReviewStatus(feat);
            const sourceCount = feat.properties.source_count ?? 1;
            return (
              <li key={feat.id}>
                <button
                  type="button"
                  onClick={() => onSelectFeature(feat.id)}
                  className={`flex min-h-[44px] w-full items-center justify-between gap-2 rounded-md border px-2.5 py-2 text-left text-xs transition ${
                    isSelected
                      ? "border-tealaction bg-teal-700/10 dark:bg-teal-500/15"
                      : "border-slate-200 bg-white hover:bg-slate-50 dark:border-posko-border dark:bg-posko-bg dark:hover:bg-slate-800/70"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 font-medium">
                      <span
                        className="h-2 w-2 shrink-0 rounded-sm"
                        style={{
                          backgroundColor:
                            HAZARD_COLOR_MAP[feat.properties.hazard_class] ?? "#64748B",
                        }}
                      />
                      <span className="truncate">
                        {LABEL_BY_CLASS[feat.properties.hazard_class] ??
                          feat.properties.hazard_class}
                      </span>
                      {sourceCount > 1 ? (
                        <span className="rounded bg-slate-200/80 px-1 py-0.2 text-[10px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          {sourceCount}×
                        </span>
                      ) : null}
                      {status !== "pending" ? (
                        <span
                          className={`rounded px-1.5 py-0.2 text-[10px] font-semibold ${
                            status === "confirmed"
                              ? "bg-green-700/20 text-green-700 dark:text-green-300"
                              : "bg-red-700/20 text-red-700 dark:text-red-300"
                          }`}
                        >
                          {status === "confirmed" ? "OK" : "Ditolak"}
                        </span>
                      ) : null}
                    </div>
                    <p
                      title={roadTitle}
                      className="mt-0.5 truncate text-[11px] text-slate-500 dark:text-slate-400"
                    >
                      {roadTitle}
                    </p>
                  </div>
                  <div className="shrink-0 text-right tabular-nums">
                    <div className="font-semibold">{formatArea(feat.properties.area_m2)}</div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400">
                      {(feat.properties.confidence_cal * 100).toFixed(0)}%
                    </div>
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
