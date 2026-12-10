import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Eye, Layers, SlidersHorizontal } from "lucide-react";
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
  const [retryNonce, setRetryNonce] = useState(0);
  const [changes, setChanges] = useState<MissionChangesResponse | null>(null);
  const [selectedPairIdx, setSelectedPairIdx] = useState(0);
  const [splitPct, setSplitPct] = useState(50);
  const [imageLayer, setImageLayer] = useState<"overlay" | "raw">("overlay");
  const [isLoading, setIsLoading] = useState(false);
  const [errorProblem, setErrorProblem] = useState<ProblemDetail | null>(null);
  const [imageLoadFailed, setImageLoadFailed] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const isDraggingRef = useRef(false);
  const lastCurrentMissionRef = useRef<string | null>(null);

  // Initialize baseline ONLY when currentMissionId changes or selected baseline disappears.
  // Prevents background 15-second mission polling from wiping user's chosen baseline/pair!
  useEffect(() => {
    if (!currentMissionId) return;
    const currentChanged = lastCurrentMissionRef.current !== currentMissionId;
    lastCurrentMissionRef.current = currentMissionId;

    setBaselineId((prev) => {
      const stillValid =
        prev && prev !== currentMissionId && missions.some((m) => m.mission_id === prev);
      if (!currentChanged && stillValid) {
        return prev;
      }
      const currentMission = missions.find((m) => m.mission_id === currentMissionId);
      if (
        currentMission?.baseline_mission_id &&
        missions.some((m) => m.mission_id === currentMission.baseline_mission_id)
      ) {
        return currentMission.baseline_mission_id;
      }
      const other = missions.find((m) => m.mission_id !== currentMissionId);
      return other?.mission_id ?? currentMissionId;
    });
  }, [currentMissionId, missions]);

  useEffect(() => {
    if (!currentMissionId || !baselineId || missions.length < 2) return;
    const controller = new AbortController();
    let cancelled = false;
    setIsLoading(true);
    setErrorProblem(null);
    setImageLoadFailed(false);

    apiClient
      .getMissionChanges(currentMissionId, baselineId, controller.signal)
      .then((res) => {
        if (!cancelled) {
          setChanges(res);
          setSelectedPairIdx(0);
        }
      })
      .catch((err) => {
        if (cancelled || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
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
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [currentMissionId, baselineId, missions.length, retryNonce]);

  const updateSplitFromClientX = (clientX: number) => {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return;
    const pct = Math.min(100, Math.max(0, ((clientX - rect.left) / rect.width) * 100));
    setSplitPct(Math.round(pct));
  };

  const activePair: ChangePairItem | undefined = changes?.pairs[selectedPairIdx];

  // Aggregate contours by change_type so duplicate labels ("Longsor Baru" x2) merge cleanly
  const aggregatedDeltas = useMemo(() => {
    if (!activePair) return [];
    const grouped = new Map<
      string,
      { change_type: string; count: number; area_m2: number; pixel_count: number; area_ratio: number }
    >();
    for (const d of activePair.deltas) {
      const existing = grouped.get(d.change_type);
      if (existing) {
        existing.count += 1;
        existing.area_m2 += d.area_m2 ?? 0;
        existing.pixel_count += d.pixel_count;
        existing.area_ratio += d.area_ratio;
      } else {
        grouped.set(d.change_type, {
          change_type: d.change_type,
          count: 1,
          area_m2: d.area_m2 ?? 0,
          pixel_count: d.pixel_count,
          area_ratio: d.area_ratio,
        });
      }
    }
    return Array.from(grouped.values()).sort((a, b) => b.area_m2 - a.area_m2);
  }, [activePair]);

  if (!currentMissionId || missions.length < 2) {
    return (
      <div className="flex h-full items-center justify-center p-6 text-center text-sm text-slate-600 dark:text-slate-400">
        {missions.length === 0
          ? "Belum ada misi untuk dibandingkan secara multi-temporal. Jalankan simulasi atau unggah 2 misi terlebih dahulu."
          : "Dibutuhkan minimal 2 misi berbeda (Baseline t₀ dan Pasca-Kejadian t₁) untuk menjalankan perbandingan Before–After."}
      </div>
    );
  }
  const beforeUrl = activePair
    ? imageLayer === "raw"
      ? activePair.warped_before_raw_url ?? activePair.before_raw_img_url ?? activePair.before_img_url
      : activePair.warped_before_overlay_url ?? activePair.before_img_url
    : "";
  const afterUrl = activePair
    ? imageLayer === "raw"
      ? activePair.after_raw_img_url ?? activePair.after_img_url
      : activePair.after_img_url
    : "";

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-4 lg:p-6">
      {/* Header Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-300 bg-white p-4 dark:border-posko-border dark:bg-posko-surface">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
            <Layers className="h-4 w-4 text-tealaction dark:text-teal-400" />
            Deteksi Perubahan Multi-Temporal (Before–After Swipe)
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Citra Sebelum (t₀) diselaraskan otomatis ke sudut kamera Sesudah (t₁) dengan Homography RANSAC (radius ≤ 20m).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div
            role="group"
            aria-label="Mode Lapisan Citra Before-After"
            className="inline-flex rounded-lg border border-slate-300 bg-slate-100 p-0.5 dark:border-posko-border dark:bg-posko-bg"
          >
            <button
              type="button"
              onClick={() => setImageLayer("overlay")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 font-medium transition ${
                imageLayer === "overlay"
                  ? "bg-tealaction text-white"
                  : "text-slate-700 hover:text-slate-900 dark:text-slate-300"
              }`}
            >
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              Overlay AI
            </button>
            <button
              type="button"
              onClick={() => setImageLayer("raw")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 font-medium transition ${
                imageLayer === "raw"
                  ? "bg-tealaction text-white"
                  : "text-slate-700 hover:text-slate-900 dark:text-slate-300"
              }`}
            >
              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
              Foto Asli
            </button>
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="baseline-select" className="font-medium text-slate-700 dark:text-slate-300">
              Misi Baseline (t₀):
            </label>
            <select
              id="baseline-select"
              value={baselineId}
              onChange={(e) => setBaselineId(e.target.value)}
              className="min-h-[38px] rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-posko-border dark:bg-posko-bg dark:text-slate-100"
            >
              {missions
                .filter((m) => m.mission_id !== currentMissionId)
                .map((m) => (
                  <option key={m.mission_id} value={m.mission_id}>
                    {m.name} ({m.mission_id.slice(-6)}) — {m.location_name.slice(0, 30)}
                  </option>
                ))}
            </select>
          </div>
        </div>
      </div>

      {errorProblem && (
        <ErrorBannerRfc7807
          problem={errorProblem}
          onRetry={() => setRetryNonce((prev) => prev + 1)}
        />
      )}

      {isLoading ? (
        <div className="h-72 animate-pulse rounded-xl bg-slate-200 dark:bg-posko-surface" />
      ) : activePair ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {/* Interactive Before-After Swipe Canvas */}
          <div className="flex flex-col gap-3 lg:col-span-2">
            <div
              ref={containerRef}
              onPointerDown={(e) => {
                isDraggingRef.current = true;
                try {
                  e.currentTarget.setPointerCapture(e.pointerId);
                } catch {
                  // Safe fallback in synthetic test environments
                }
                updateSplitFromClientX(e.clientX);
              }}
              onPointerMove={(e) => {
                if (isDraggingRef.current) updateSplitFromClientX(e.clientX);
              }}
              onPointerUp={(e) => {
                isDraggingRef.current = false;
                try {
                  if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                    e.currentTarget.releasePointerCapture(e.pointerId);
                  }
                } catch {
                  // Non-fatal
                }
              }}
              onPointerCancel={() => {
                isDraggingRef.current = false;
              }}
              className="relative aspect-video w-full select-none overflow-hidden rounded-xl border border-slate-300 bg-posko-bg touch-none dark:border-posko-border"
              aria-label="Perbandingan citra Before-After"
            >
              <img
                src={afterUrl}
                alt={`Sesudah (${activePair.current_frame_id})`}
                width={640}
                height={360}
                decoding="async"
                onError={() => setImageLoadFailed(true)}
                className="pointer-events-none h-full w-full object-cover"
              />

              <div
                className="pointer-events-none absolute inset-0 overflow-hidden"
                style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
              >
                <img
                  src={beforeUrl}
                  alt={`Sebelum (${activePair.baseline_frame_id})`}
                  width={640}
                  height={360}
                  decoding="async"
                  onError={() => setImageLoadFailed(true)}
                  className="h-full w-full object-cover"
                />
              </div>
              {imageLoadFailed ? (
                <div className="pointer-events-none absolute inset-x-3 bottom-3 rounded-md border border-amber-500/60 bg-slate-950/90 px-3 py-1.5 text-xs text-amber-200">
                  Sebagian citra keyframe gagal dimuat. Coba beralih antara mode &ldquo;Overlay AI&rdquo; dan &ldquo;Foto Asli&rdquo;.
                </div>
              ) : null}

              <div
                className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow"
                style={{ left: `${splitPct}%` }}
              >
                <div className="absolute top-1/2 -ml-4 -mt-4 flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-tealaction text-white">
                  <SlidersHorizontal className="h-4 w-4" />
                </div>
              </div>

              <span className="absolute left-3 top-3 rounded bg-slate-950/85 px-2 py-0.5 text-[11px] font-semibold text-white">
                SEBELUM (t₀
                {(imageLayer === "raw"
                  ? activePair.warped_before_raw_url
                  : activePair.warped_before_overlay_url)
                  ? " · Ter-warp"
                  : ""}
                )
              </span>
              <span className="absolute right-3 top-3 rounded bg-teal-900/90 px-2 py-0.5 text-[11px] font-semibold text-white">
                SESUDAH (t₁)
              </span>
            </div>

            <div className="flex items-center gap-3 px-1">
              <span className="text-xs font-medium text-slate-600 dark:text-slate-400">Sebelum</span>
              <input
                type="range"
                min={0}
                max={100}
                value={splitPct}
                aria-label="Geser perbandingan Before-After"
                aria-valuetext={`${splitPct}% Sesudah`}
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
          <div className="flex flex-col gap-3 rounded-xl border border-slate-300 bg-white p-4 dark:border-posko-border dark:bg-posko-surface">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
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
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
                <div className="text-slate-600 dark:text-slate-400">Jarak GPS</div>
                <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                  {activePair.distance_m.toFixed(1)} m
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
                <div className="text-slate-600 dark:text-slate-400">Detektor Fitur</div>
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
            ) : aggregatedDeltas.length === 0 ? (
              <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600 dark:bg-posko-bg dark:text-slate-400">
                Tidak terdeteksi perubahan bahaya baru yang signifikan pada pasangan keyframe ini.
              </p>
            ) : (
              <ul className="space-y-2">
                {aggregatedDeltas.map((d) => {
                  const meta = DELTA_LABELS[d.change_type] ?? {
                    label: d.change_type,
                    color: "#EA580C",
                  };
                  const areaDisplay =
                    d.area_m2 > 0
                      ? `${d.area_m2.toLocaleString("id-ID", { maximumFractionDigits: 1 })} m²`
                      : `${d.pixel_count.toLocaleString("id-ID")} px`;
                  return (
                    <li
                      key={d.change_type}
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 p-2.5 text-xs dark:border-posko-border"
                    >
                      <span className="flex min-w-0 items-center gap-2 font-medium text-slate-900 dark:text-slate-100">
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: meta.color }}
                        />
                        <span className="truncate">{meta.label}</span>
                        {d.count > 1 ? (
                          <span className="shrink-0 rounded bg-slate-200 px-1.5 py-0.5 text-[11px] font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                            {d.count} zona
                          </span>
                        ) : null}
                      </span>
                      <span className="shrink-0 font-mono text-slate-700 dark:text-slate-300">
                        +{areaDisplay} ({(d.area_ratio * 100).toFixed(1)}%)
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}

            {changes && changes.pairs.length > 1 && (
              <div className="mt-auto border-t border-slate-200 pt-3 dark:border-posko-border">
                <div className="mb-1.5 text-xs font-medium text-slate-600 dark:text-slate-400">
                  Pilih Pasangan Keyframe ({changes.pairs.length}):
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {changes.pairs.map((p, idx) => (
                    <button
                      key={`${p.baseline_frame_id}-${p.current_frame_id}`}
                      type="button"
                      onClick={() => setSelectedPairIdx(idx)}
                      className={`min-h-[36px] rounded-md px-2.5 py-1 text-xs font-mono ${
                        idx === selectedPairIdx
                          ? "bg-tealaction text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-posko-bg dark:text-slate-300"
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
        <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-posko-border dark:text-slate-400">
          Tidak ditemukan pasangan keyframe dalam radius 20 meter antar kedua misi yang dipilih.
        </div>
      )}
    </div>
  );
}

export default BeforeAfterPage;
