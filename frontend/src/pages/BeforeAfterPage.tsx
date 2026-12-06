import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Layers, SlidersHorizontal } from "lucide-react";
import type {
  ChangePairItem,
  MissionChangesResponse,
  MissionSummary,
  ProblemDetail,
} from "../entities/mission/types";
import { ApiProblemClientError, apiClient } from "../shared/api/client";
import { ErrorBannerRfc7807 } from "../shared/ui/UiStates";

interface BeforeAfterPageProps {
  missions: MissionSummary[];
  currentMissionId: string | null;
}

const DELTA_LABELS: Record<string, { label: string; color: string }> = {
  NEW_LANDSLIDE: { label: "Longsor Baru", color: "#DC2626" },
  FLOOD_EXPANSION: { label: "Perluasan Genangan / Galodo", color: "#EA580C" },
  CHANNEL_BLOCKAGE: { label: "Sumbatan Alur / Debris", color: "#9333EA" },
};

export function BeforeAfterPage({ missions, currentMissionId }: BeforeAfterPageProps) {
  const [baselineId, setBaselineId] = useState<string>("");
  const [changes, setChanges] = useState<MissionChangesResponse | null>(null);
  const [selectedPairIdx, setSelectedPairIdx] = useState(0);
  const [splitPct, setSplitPct] = useState(50);
  const [isLoading, setIsLoading] = useState(false);
  const [errorProblem, setErrorProblem] = useState<ProblemDetail | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const isDraggingRef = useRef(false);

  useEffect(() => {
    if (!currentMissionId) return;
    const other = missions.find((m) => m.mission_id !== currentMissionId);
    setBaselineId(other?.mission_id ?? currentMissionId);
  }, [currentMissionId, missions]);

  useEffect(() => {
    if (!currentMissionId || !baselineId) return;
    let cancelled = false;
    setIsLoading(true);
    setErrorProblem(null);

    apiClient
      .getMissionChanges(currentMissionId, baselineId)
      .then((res) => {
        if (!cancelled) {
          setChanges(res);
          setSelectedPairIdx(0);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorProblem(
            err instanceof ApiProblemClientError
              ? err.problem
              : {
                  type: "about:blank",
                  title: "Gagal Memuat Deteksi Perubahan",
                  status: 500,
                  detail: "Tidak dapat membandingkan pasangan misi multi-temporal.",
                  instance: `/api/v1/missions/${currentMissionId}/changes`,
                }
          );
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [currentMissionId, baselineId]);

  const updateSplitFromClientX = (clientX: number) => {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return;
    const pct = Math.min(100, Math.max(0, ((clientX - rect.left) / rect.width) * 100));
    setSplitPct(Math.round(pct));
  };

  if (!currentMissionId || missions.length === 0) {
    return (
      <div className="flex h-full items-center justify-center p-6 text-center text-sm text-slate-500 dark:text-slate-400">
        Belum ada misi untuk dibandingkan secara multi-temporal. Jalankan simulasi atau ingest 2 misi terlebih dahulu.
      </div>
    );
  }

  const activePair: ChangePairItem | undefined = changes?.pairs[selectedPairIdx];

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-4 lg:p-6">
      {/* Header Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
            <Layers className="h-4 w-4 text-teal-600" />
            Deteksi Perubahan Multi-Temporal (Before–After Swipe)
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Penyelarasan AKAZE/ORB + RANSAC Homography pada keyframe terdekat (radius ≤ 20m).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <label htmlFor="baseline-select" className="font-medium text-slate-700 dark:text-slate-300">
            Misi Baseline (t₀):
          </label>
          <select
            id="baseline-select"
            value={baselineId}
            onChange={(e) => setBaselineId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
          >
            {missions.map((m) => (
              <option key={m.mission_id} value={m.mission_id}>
                {m.mission_id} — {m.location_name.slice(0, 36)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {errorProblem && (
        <ErrorBannerRfc7807
          problem={errorProblem}
          onRetry={() => setBaselineId((prev) => prev)}
        />
      )}

      {isLoading ? (
        <div className="h-72 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
      ) : activePair ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {/* Interactive Before-After Swipe Canvas (Touch + Mouse + Keyboard) */}
          <div className="flex flex-col gap-3 lg:col-span-2">
            <div
              ref={containerRef}
              onPointerDown={(e) => {
                isDraggingRef.current = true;
                updateSplitFromClientX(e.clientX);
              }}
              onPointerMove={(e) => {
                if (isDraggingRef.current) updateSplitFromClientX(e.clientX);
              }}
              onPointerUp={() => {
                isDraggingRef.current = false;
              }}
              onPointerLeave={() => {
                isDraggingRef.current = false;
              }}
              className="relative aspect-video w-full select-none overflow-hidden rounded-xl border border-slate-300 bg-slate-950 touch-none dark:border-slate-700"
              aria-label="Perbandingan citra Before-After"
            >
              {/* After (t1) Full Background */}
              <img
                src={activePair.after_img_url}
                alt={`Sesudah (${activePair.current_frame_id})`}
                className="pointer-events-none h-full w-full object-cover"
              />

              {/* Before (t0) Clipped Overlay */}
              <div
                className="pointer-events-none absolute inset-0 overflow-hidden"
                style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
              >
                <img
                  src={activePair.before_img_url}
                  alt={`Sebelum (${activePair.baseline_frame_id})`}
                  className="h-full w-full object-cover"
                />
              </div>

              {/* Divider Handle */}
              <div
                className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow"
                style={{ left: `${splitPct}%` }}
              >
                <div className="absolute top-1/2 -ml-4 -mt-4 flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-teal-700 text-white">
                  <SlidersHorizontal className="h-4 w-4" />
                </div>
              </div>

              {/* Corner Labels */}
              <span className="absolute left-3 top-3 rounded bg-slate-950/80 px-2 py-0.5 text-[11px] font-semibold text-white">
                SEBELUM (t₀): {activePair.baseline_frame_id}
              </span>
              <span className="absolute right-3 top-3 rounded bg-teal-900/90 px-2 py-0.5 text-[11px] font-semibold text-white">
                SESUDAH (t₁): {activePair.current_frame_id}
              </span>
            </div>

            {/* Accessible Range Slider (Touch & Keyboard) */}
            <div className="flex items-center gap-3 px-1">
              <span className="text-xs font-medium text-slate-600 dark:text-slate-400">Sebelum</span>
              <input
                type="range"
                min={0}
                max={100}
                value={splitPct}
                aria-label="Geser perbandingan Before-After"
                onChange={(e) => setSplitPct(Number(e.target.value))}
                className="h-2 w-full cursor-pointer accent-teal-700"
              />
              <span className="text-xs font-medium text-slate-600 dark:text-slate-400">Sesudah</span>
              <span className="w-10 text-right font-mono text-xs text-slate-700 dark:text-slate-300">
                {splitPct}%
              </span>
            </div>
          </div>

          {/* Right Panel: Alignment Status & Delta Findings */}
          <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Status Homografi
              </span>
              {activePair.alignment_status === "ALIGNED" ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" /> ALIGNED ({activePair.inliers} inliers)
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                  <AlertTriangle className="h-3.5 w-3.5" /> UNALIGNED
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-950">
                <div className="text-slate-500">Jarak GPS</div>
                <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                  {activePair.distance_m.toFixed(1)} m
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-950">
                <div className="text-slate-500">Detektor Fitur</div>
                <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                  {activePair.detector_used}
                </div>
              </div>
            </div>

            {activePair.alignment_status === "UNALIGNED" ? (
              <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                Fitur visual antar frame tidak mencukupi (&lt; 15 inliers). Sistem secara jujur menandai{" "}
                <strong>UNALIGNED</strong> dan tidak mengarang peta perubahan.
              </p>
            ) : activePair.deltas.length === 0 ? (
              <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600 dark:bg-slate-950 dark:text-slate-400">
                Tidak terdeteksi perubahan bahaya baru yang signifikan pada pasangan keyframe ini.
              </p>
            ) : (
              <ul className="space-y-2">
                {activePair.deltas.map((d, idx) => {
                  const meta = DELTA_LABELS[d.change_type] ?? {
                    label: d.change_type,
                    color: "#EA580C",
                  };
                  return (
                    <li
                      key={`${d.change_type}-${idx}`}
                      className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800"
                    >
                      <span className="flex items-center gap-2 font-medium text-slate-900 dark:text-slate-100">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: meta.color }}
                        />
                        {meta.label}
                      </span>
                      <span className="font-mono text-slate-600 dark:text-slate-400">
                        {d.pixel_count} px
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}

            {/* Pair Selector */}
            {changes && changes.pairs.length > 1 && (
              <div className="mt-auto border-t border-slate-200 pt-3 dark:border-slate-800">
                <div className="mb-1.5 text-xs font-medium text-slate-600 dark:text-slate-400">
                  Pilih Pasangan Keyframe ({changes.pairs.length}):
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {changes.pairs.map((p, idx) => (
                    <button
                      key={`${p.baseline_frame_id}-${p.current_frame_id}`}
                      type="button"
                      onClick={() => setSelectedPairIdx(idx)}
                      className={`rounded-md px-2 py-1 text-xs font-mono ${
                        idx === selectedPairIdx
                          ? "bg-teal-700 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      #{idx + 1}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
          Tidak ditemukan pasangan keyframe dalam radius 20 meter antar kedua misi yang dipilih.
        </div>
      )}
    </div>
  );
}
