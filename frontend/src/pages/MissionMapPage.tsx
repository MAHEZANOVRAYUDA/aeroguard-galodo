import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  MapPin,
  Moon,
  Play,
  Radio,
  Sun,
  XCircle,
} from "lucide-react";
import {
  HAZARD_CLASSES,
  HAZARD_COLOR_MAP,
  type GeoJsonFeature,
  type GeoJsonFeatureCollection,
  type KeyframeItem,
  type MissionSummary,
  type ProblemDetail,
  type ReviewStatus,
  type SystemHealth,
} from "../entities/mission/types";
import { OfflineHazardMap } from "../features/map/OfflineHazardMap";
import { BeforeAfterPage } from "./BeforeAfterPage";
import { ApiProblemClientError, apiClient } from "../shared/api/client";
import {
  EmptyMissionState,
  ErrorBannerRfc7807,
  MissionSkeleton,
} from "../shared/ui/UiStates";

const PRIORITY_BY_CLASS: Record<string, number> = Object.fromEntries(
  HAZARD_CLASSES.map((c) => [c.key, c.priority])
);

const LABEL_BY_CLASS: Record<string, string> = Object.fromEntries(
  HAZARD_CLASSES.map((c) => [c.key, c.shortLabel])
);

function formatArea(areaM2: number): string {
  return `${areaM2.toLocaleString("id-ID", { maximumFractionDigits: 1 })} m²`;
}

export function MissionMapPage() {
  const [activeTab, setActiveTab] = useState<"map" | "before_after">("map");
  const [isDark, setIsDark] = useState(true);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [missions, setMissions] = useState<MissionSummary[]>([]);
  const [selectedMissionId, setSelectedMissionId] = useState<string | null>(null);
  const [geojson, setGeojson] = useState<GeoJsonFeatureCollection | null>(null);
  const [keyframes, setKeyframes] = useState<KeyframeItem[]>([]);
  const [selectedFeatureId, setSelectedFeatureId] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isSimulating, setIsSimulating] = useState(false);
  const [errorProblem, setErrorProblem] = useState<ProblemDetail | null>(null);
  const [optimisticStatus, setOptimisticStatus] = useState<Record<string, ReviewStatus>>({});
  const [visibleClasses, setVisibleClasses] = useState<Record<string, boolean>>({
    flood_galodo: true,
    landslide_scar: true,
    debris_blocked_road: true,
    affected_structure: true,
    normal_water: true,
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
  }, [isDark]);

  const loadMissionDetails = useCallback(async (missionId: string) => {
    const [geo, kfs] = await Promise.all([
      apiClient.getMissionGeoJson(missionId),
      apiClient.getMissionKeyframes(missionId),
    ]);
    setGeojson(geo);
    setKeyframes(kfs.items);
    setSelectedFeatureId(geo.features[0]?.id ?? null);
  }, []);

  const refreshAll = useCallback(
    async (preferredMissionId?: string) => {
      setIsLoading(true);
      setErrorProblem(null);
      try {
        const [healthRes, missionsRes] = await Promise.all([
          apiClient.getSystemHealth(),
          apiClient.listMissions(50),
        ]);
        setHealth(healthRes);
        setMissions(missionsRes.items);

        const targetId = preferredMissionId ?? missionsRes.items[0]?.mission_id ?? null;
        setSelectedMissionId(targetId);

        if (targetId) {
          await loadMissionDetails(targetId);
        } else {
          setGeojson(null);
          setKeyframes([]);
          setSelectedFeatureId(null);
        }
      } catch (err) {
        if (err instanceof ApiProblemClientError) {
          setErrorProblem(err.problem);
        } else {
          setErrorProblem({
            type: "about:blank",
            title: "Gagal Memuat Data Posko",
            status: 500,
            detail: "Terjadi kesalahan tak terduga saat memuat data misi lokal.",
            instance: "/api/v1/missions",
          });
        }
      } finally {
        setIsLoading(false);
      }
    },
    [loadMissionDetails]
  );

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const handleSelectMission = async (missionId: string) => {
    setSelectedMissionId(missionId);
    setIsLoading(true);
    setErrorProblem(null);
    try {
      await loadMissionDetails(missionId);
    } catch (err) {
      if (err instanceof ApiProblemClientError) {
        setErrorProblem(err.problem);
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleSimulateIngest = async () => {
    setIsSimulating(true);
    setErrorProblem(null);
    try {
      const created = await apiClient.simulateIngest("Koridor Lembah Anai, Sumatera Barat", 4);
      await refreshAll(created.mission_id);
    } catch (err) {
      if (err instanceof ApiProblemClientError) {
        setErrorProblem(err.problem);
      }
    } finally {
      setIsSimulating(false);
    }
  };

  const handleToggleClass = (classKey: string) => {
    setVisibleClasses((prev) => ({ ...prev, [classKey]: prev[classKey] === false }));
  };

  const handleOptimisticReview = async (
    polyId: string,
    verdict: "confirmed" | "rejected"
  ) => {
    const previous = optimisticStatus[polyId];
    // Optimistic UI update: badge changes immediately on tap
    setOptimisticStatus((prev) => ({ ...prev, [polyId]: verdict }));
    try {
      await apiClient.submitPolygonReview(polyId, {
        verdict,
        is_hard_negative: verdict === "rejected",
      });
    } catch (err) {
      // Graceful rollback if background persistence fails
      setOptimisticStatus((prev) => {
        const next = { ...prev };
        if (previous === undefined) {
          delete next[polyId];
        } else {
          next[polyId] = previous;
        }
        return next;
      });
      setErrorProblem(
        err instanceof ApiProblemClientError
          ? err.problem
          : {
              type: "about:blank",
              title: "Gagal Menyimpan Verifikasi",
              status: 500,
              detail: "Perubahan status dibatalkan karena server lokal gagal menyimpan verifikasi.",
              instance: `/api/v1/polygons/${polyId}/review`,
            }
      );
    }
  };

  const activeMission = useMemo(
    () => missions.find((m) => m.mission_id === selectedMissionId) ?? null,
    [missions, selectedMissionId]
  );

  const sortedFeatures = useMemo(() => {
    const features = geojson?.features ?? [];
    return [...features].sort((a, b) => {
      const roadDiff = Number(b.properties.intersects_road) - Number(a.properties.intersects_road);
      if (roadDiff !== 0) return roadDiff;
      const prioA = PRIORITY_BY_CLASS[a.properties.hazard_class] ?? 99;
      const prioB = PRIORITY_BY_CLASS[b.properties.hazard_class] ?? 99;
      if (prioA !== prioB) return prioA - prioB;
      return b.properties.area_m2 - a.properties.area_m2;
    });
  }, [geojson]);

  const selectedFeature: GeoJsonFeature | null = useMemo(() => {
    if (!selectedFeatureId || !geojson) return null;
    return geojson.features.find((f) => f.id === selectedFeatureId) ?? null;
  }, [geojson, selectedFeatureId]);

  const selectedKeyframe: KeyframeItem | null = useMemo(() => {
    if (!selectedFeature) return null;
    return keyframes.find((k) => k.frame_id === selectedFeature.properties.frame_id) ?? null;
  }, [keyframes, selectedFeature]);

  const activeReviewStatus = (feature: GeoJsonFeature): ReviewStatus =>
    optimisticStatus[feature.id] ?? feature.properties.review_status;

  return (
    <div className="flex min-h-screen flex-col bg-sunlight-bg text-slate-900 dark:bg-posko-bg dark:text-slate-100 lg:h-screen lg:overflow-hidden">
      {/* Top Operational Header */}
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-300 bg-white px-4 py-2.5 dark:border-posko-border dark:bg-posko-surface">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-tealaction text-white">
            <Radio className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold tracking-tight sm:text-base">
              AEROGUARD-GALODO
            </h1>
            <p className="truncate text-xs text-slate-600 dark:text-slate-400">
              Offline Edge-AI Web-GIS Kebencanaan Sumatera Barat
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* View Tab Switcher: Peta Bahaya vs Before-After */}
          <div
            role="tablist"
            aria-label="Mode Tampilan Web-GIS"
            className="inline-flex rounded-md border border-slate-300 bg-slate-100 p-0.5 text-xs dark:border-posko-border dark:bg-posko-bg"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "map"}
              onClick={() => setActiveTab("map")}
              className={`rounded px-2.5 py-1 font-medium transition ${
                activeTab === "map"
                  ? "bg-tealaction text-white"
                  : "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
              }`}
            >
              Peta Bahaya
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "before_after"}
              onClick={() => setActiveTab("before_after")}
              className={`rounded px-2.5 py-1 font-medium transition ${
                activeTab === "before_after"
                  ? "bg-tealaction text-white"
                  : "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
              }`}
            >
              Before–After
            </button>
          </div>

          {/* Live Edge System Health Badge */}
          <div
            aria-label="Status Sistem Edge"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs font-medium dark:border-posko-border dark:bg-posko-bg"
          >
            <Activity
              className={`h-3.5 w-3.5 ${
                health?.status === "ONLINE"
                  ? "text-hazard-verified"
                  : health?.status === "DEGRADED"
                    ? "text-hazard-structure"
                    : "text-slate-400"
              }`}
              aria-hidden="true"
            />
            <span>{health?.status ?? "OFFLINE"}</span>
            {health ? (
              <span className="hidden tabular-nums text-slate-500 dark:text-slate-400 sm:inline">
                · {health.inference_backend.toUpperCase()} · {health.telemetry.ram_used_mb.toFixed(0)} MB
              </span>
            ) : null}
          </div>

          {health ? (
            <div
              title="Antrean Store-and-Forward Offline SQLite"
              className="hidden items-center gap-1 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs tabular-nums dark:border-posko-border dark:bg-posko-bg md:inline-flex"
            >
              <Database className="h-3.5 w-3.5 text-tealaction dark:text-teal-400" aria-hidden="true" />
              <span>Antrean: {health.sync_queue.pending}</span>
            </div>
          ) : null}

          <button
            type="button"
            onClick={handleSimulateIngest}
            disabled={isSimulating}
            className="inline-flex items-center gap-1.5 rounded-md bg-tealaction px-3 py-1.5 text-xs font-medium text-white transition hover:bg-tealaction-hover focus:outline-none focus:ring-2 focus:ring-teal-500 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{isSimulating ? "Memproses..." : "Simulasi Lembah Anai"}</span>
          </button>

          <button
            type="button"
            onClick={() => setIsDark((prev) => !prev)}
            aria-label={isDark ? "Ubah ke Mode Sunlight" : "Ubah ke Mode Posko Gelap"}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {isDark ? (
              <>
                <Sun className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                <span className="hidden sm:inline">Sunlight</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5 text-slate-700" aria-hidden="true" />
                <span className="hidden sm:inline">Posko</span>
              </>
            )}
          </button>
        </div>
      </header>

      {/* Main 70% Map / 30% Operational Panel Layout or Before-After Swipe */}
      {activeTab === "before_after" ? (
        <main className="flex-1 overflow-hidden">
          <BeforeAfterPage missions={missions} currentMissionId={selectedMissionId} />
        </main>
      ) : (
      <main className="grid flex-1 grid-cols-1 lg:grid-cols-10 lg:overflow-hidden">
        <div className="lg:col-span-7 lg:h-full">
          <OfflineHazardMap
            geojson={geojson}
            selectedPolyId={selectedFeatureId}
            visibleClasses={visibleClasses}
            isDark={isDark}
            onToggleClass={handleToggleClass}
            onSelectFeature={(feat) => setSelectedFeatureId(feat.id)}
          />
        </div>

        {/* 30% Side Panel / Mobile Bottom Sheet */}
        <aside
          aria-label="Panel Ringkasan Misi & Verifikasi"
          className="flex flex-col bg-white dark:bg-posko-surface lg:col-span-3 lg:h-full lg:overflow-y-auto"
        >
          {errorProblem ? (
            <div className="p-4">
              <ErrorBannerRfc7807 problem={errorProblem} onRetry={() => void refreshAll()} />
            </div>
          ) : isLoading || isSimulating ? (
            <MissionSkeleton
              stageLabel={
                isSimulating ? "Menjalankan Pipeline Edge Simulasi..." : "Memuat Peta & Poligon Misi..."
              }
            />
          ) : missions.length === 0 ? (
            <div className="p-4">
              <EmptyMissionState onSimulate={handleSimulateIngest} isSimulating={isSimulating} />
            </div>
          ) : (
            <div className="flex flex-col gap-4 p-4">
              {/* Mission Selector */}
              <div>
                <label
                  htmlFor="mission-select"
                  className="mb-1 block text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400"
                >
                  Misi Survei Aktif
                </label>
                <select
                  id="mission-select"
                  value={selectedMissionId ?? ""}
                  onChange={(e) => void handleSelectMission(e.target.value)}
                  className="w-full rounded-md border border-slate-300 bg-slate-50 px-2.5 py-2 text-sm font-medium text-slate-900 focus:border-tealaction focus:outline-none dark:border-posko-border dark:bg-posko-bg dark:text-slate-100"
                >
                  {missions.map((m) => (
                    <option key={m.mission_id} value={m.mission_id}>
                      {m.name} — {m.location_name}
                    </option>
                  ))}
                </select>
                {activeMission ? (
                  <p
                    title={activeMission.location_name}
                    className="mt-1 truncate text-xs text-slate-600 dark:text-slate-400"
                  >
                    Lokasi: {activeMission.location_name}
                  </p>
                ) : null}
              </div>

              {/* 3 Core Disaster Metrics (tabular-nums) */}
              {activeMission ? (
                <div className="grid grid-cols-3 gap-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
                    <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                      Banjir / Galodo
                    </div>
                    <div className="mt-1 text-sm font-semibold tabular-nums text-hazard-flood">
                      {formatArea(activeMission.total_flood_m2)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
                    <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                      Longsor
                    </div>
                    <div className="mt-1 text-sm font-semibold tabular-nums text-hazard-landslide">
                      {formatArea(activeMission.total_landslide_m2)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
                    <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                      Jalan Putus
                    </div>
                    <div className="mt-1 text-sm font-semibold tabular-nums text-hazard-debris">
                      {activeMission.blocked_roads_count} ruas
                    </div>
                  </div>
                </div>
              ) : null}

              {/* Offline Sitrep PDF & Active Learning ZIP Export */}
              {activeMission ? (
                <div className="grid grid-cols-2 gap-2">
                  <a
                    href={apiClient.getSitrepPdfUrl(activeMission.mission_id)}
                    download={`sitrep_${activeMission.mission_id}.pdf`}
                    className="inline-flex items-center justify-center rounded-md border border-tealaction bg-tealaction/10 px-2.5 py-1.5 text-xs font-medium text-tealaction transition hover:bg-tealaction hover:text-white dark:text-teal-300"
                  >
                    Unduh Sitrep PDF
                  </a>
                  <a
                    href={apiClient.getActiveLearningZipUrl(activeMission.mission_id)}
                    download={`active_learning_${activeMission.mission_id}.zip`}
                    className="inline-flex items-center justify-center rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    Ekspor Active Learning
                  </a>
                </div>
              ) : null}

              {/* Selected Polygon Evidence & 1-Tap Optimistic Verification */}
              {selectedFeature ? (
                <div className="rounded-lg border border-slate-300 bg-slate-50 p-3 dark:border-posko-border dark:bg-posko-bg">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
                      <span
                        className="h-2.5 w-2.5 rounded-sm"
                        style={{
                          backgroundColor:
                            HAZARD_COLOR_MAP[selectedFeature.properties.hazard_class] ?? "#64748B",
                        }}
                      />
                      {LABEL_BY_CLASS[selectedFeature.properties.hazard_class] ??
                        selectedFeature.properties.hazard_class}
                    </span>
                    <span
                      data-testid="selected-review-badge"
                      className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                        activeReviewStatus(selectedFeature) === "confirmed"
                          ? "bg-green-700/20 text-green-700 dark:text-green-300"
                          : activeReviewStatus(selectedFeature) === "rejected"
                            ? "bg-red-700/20 text-red-700 dark:text-red-300"
                            : "bg-amber-600/20 text-amber-800 dark:text-amber-300"
                      }`}
                    >
                      {activeReviewStatus(selectedFeature) === "confirmed"
                        ? "Terkonfirmasi"
                        : activeReviewStatus(selectedFeature) === "rejected"
                          ? "Ditolak"
                          : "Menunggu Verifikasi"}
                    </span>
                  </div>

                  <div className="mt-2 grid grid-cols-2 gap-2 text-xs tabular-nums">
                    <div>
                      <span className="text-slate-500 dark:text-slate-400">Estimasi Luas: </span>
                      <span className="font-semibold">
                        {formatArea(selectedFeature.properties.area_m2)}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-500 dark:text-slate-400">Confidence: </span>
                      <span className="font-semibold">
                        {(selectedFeature.properties.confidence_cal * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>

                  {selectedFeature.properties.intersects_road &&
                  selectedFeature.properties.road_name ? (
                    <div
                      title={selectedFeature.properties.road_name}
                      className="mt-2 flex items-center gap-1.5 rounded bg-purple-700/15 px-2 py-1 text-xs text-purple-900 dark:text-purple-200"
                    >
                      <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span className="truncate">
                        Akses Terdampak: {selectedFeature.properties.road_name}
                      </span>
                    </div>
                  ) : null}

                  {selectedKeyframe ? (
                    <figure className="mt-2.5 overflow-hidden rounded-md border border-slate-300 dark:border-posko-border">
                      <img
                        src={selectedKeyframe.overlay_img_url}
                        alt={`Bukti udara overlay ${selectedFeature.id}`}
                        className="h-36 w-full object-cover"
                      />
                      <figcaption className="bg-slate-200/80 px-2 py-1 text-[11px] tabular-nums text-slate-700 dark:bg-posko-surface dark:text-slate-400">
                        {selectedKeyframe.lat.toFixed(5)}, {selectedKeyframe.lon.toFixed(5)} · AGL{" "}
                        {selectedKeyframe.alt_agl.toFixed(1)} m
                      </figcaption>
                    </figure>
                  ) : null}

                  <div className="mt-3 flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleOptimisticReview(selectedFeature.id, "confirmed")}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-hazard-verified px-3 py-1.5 text-xs font-medium text-white hover:bg-green-800 focus:outline-none focus:ring-2 focus:ring-green-500"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Konfirmasi Temuan
                    </button>
                    <button
                      type="button"
                      onClick={() => handleOptimisticReview(selectedFeature.id, "rejected")}
                      className="inline-flex items-center justify-center gap-1 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-200 dark:border-posko-border dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                      Tolak
                    </button>
                  </div>
                </div>
              ) : null}

              {/* Priority-Sorted Findings List */}
              <div>
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Daftar Temuan Prioritas ({sortedFeatures.length})
                </h2>
                <ul className="space-y-1.5">
                  {sortedFeatures.map((feat) => {
                    const isSelected = feat.id === selectedFeatureId;
                    const roadTitle = feat.properties.road_name ?? "Area lereng / lembah";
                    return (
                      <li key={feat.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedFeatureId(feat.id)}
                          className={`flex w-full items-center justify-between gap-2 rounded-md border px-2.5 py-2 text-left text-xs transition ${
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
              </div>
            </div>
          )}
        </aside>
      </main>
      )}
    </div>
  );
}
