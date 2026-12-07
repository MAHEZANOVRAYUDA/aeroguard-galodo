import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  Download,
  FileJson,
  Film,
  Moon,
  Play,
  Radio,
  Sun,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  HAZARD_CLASSES,
  type BasemapInfo,
  type GeoJsonFeature,
  type GeoJsonFeatureCollection,
  type KeyframeItem,
  type MissionSummary,
  type ProblemDetail,
  type ReviewStatus,
  type SystemHealth,
} from "../entities/mission/types";
import { OfflineHazardMap } from "../features/map/OfflineHazardMap";
import { PriorityFindingsList } from "../features/mission/PriorityFindingsList";
import { PolygonEvidenceCard } from "../features/review/PolygonEvidenceCard";
import { ApiProblemClientError, apiClient, type SyncQueueItem } from "../shared/api/client";
import {
  EmptyMissionState,
  ErrorBannerRfc7807,
  MissionSkeleton,
} from "../shared/ui/UiStates";

const BeforeAfterPage = lazy(() => import("./BeforeAfterPage"));

const PRIORITY_BY_CLASS: Record<string, number> = Object.fromEntries(
  HAZARD_CLASSES.map((c) => [c.key, c.priority])
);

function formatArea(areaM2: number): string {
  return `${areaM2.toLocaleString("id-ID", { maximumFractionDigits: 1 })} m²`;
}

function formatWibShort(isoStr: string): string {
  try {
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return "";
    return dt.toLocaleString("id-ID", {
      timeZone: "Asia/Jakarta",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

function toProblemDetail(err: unknown, fallbackTitle: string, instance: string): ProblemDetail {
  if (err instanceof ApiProblemClientError) {
    return err.problem;
  }
  return {
    type: "about:blank",
    title: fallbackTitle,
    status: 500,
    detail: "Terjadi kesalahan tak terduga saat berkomunikasi dengan server lokal posko.",
    instance,
  };
}

export function MissionMapPage() {
  const [activeTab, setActiveTab] = useState<"map" | "before_after">("map");
  const [isDark, setIsDark] = useState(true);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [missions, setMissions] = useState<MissionSummary[]>([]);
  const [selectedMissionId, setSelectedMissionId] = useState<string | null>(null);
  const [geojson, setGeojson] = useState<GeoJsonFeatureCollection | null>(null);
  const [keyframes, setKeyframes] = useState<KeyframeItem[]>([]);
  const [roadsGeoJson, setRoadsGeoJson] = useState<GeoJSON.FeatureCollection | null>(null);
  const [basemapInfo, setBasemapInfo] = useState<BasemapInfo | null>(null);
  const [selectedFeatureId, setSelectedFeatureId] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isSimulating, setIsSimulating] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<"pdf" | "zip" | "geojson" | null>(null);
  const [errorProblem, setErrorProblem] = useState<ProblemDetail | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [optimisticStatus, setOptimisticStatus] = useState<Record<string, ReviewStatus>>({});
  const [visibleClasses, setVisibleClasses] = useState<Record<string, boolean>>({
    flood_galodo: true,
    landslide_scar: true,
    debris_blocked_road: true,
    affected_structure: true,
  });

  // Modals
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [uploadVideoFile, setUploadVideoFile] = useState<File | null>(null);
  const [uploadSrtFile, setUploadSrtFile] = useState<File | null>(null);
  const [uploadLocation, setUploadLocation] = useState("Koridor Lembah Anai, Sumatera Barat");
  const [isVideoModalOpen, setIsVideoModalOpen] = useState(false);
  const [isHealthModalOpen, setIsHealthModalOpen] = useState(false);
  const [queueItems, setQueueItems] = useState<SyncQueueItem[]>([]);

  const missionAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
  }, [isDark]);

  useEffect(() => {
    if (!toastMessage) return;
    const timer = window.setTimeout(() => setToastMessage(null), 3200);
    return () => window.clearTimeout(timer);
  }, [toastMessage]);

  // Load static offline GIS context (OSM roads & PMTiles availability) once
  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([
      apiClient.getBasemapInfo(controller.signal),
      apiClient.getOfflineRoads(controller.signal),
    ]).then(([infoRes, roadsRes]) => {
      if (infoRes.status === "fulfilled") setBasemapInfo(infoRes.value);
      if (roadsRes.status === "fulfilled") setRoadsGeoJson(roadsRes.value);
    });
    return () => controller.abort();
  }, []);

  const loadMissionDetails = useCallback(async (missionId: string, signal?: AbortSignal) => {
    const [geo, kfs] = await Promise.all([
      apiClient.getMissionGeoJson(missionId, signal),
      apiClient.getMissionKeyframes(missionId, signal),
    ]);
    setGeojson(geo);
    setKeyframes(kfs.items);
    const firstActive = geo.features.find((f) => f.properties.review_status !== "rejected");
    setSelectedFeatureId(firstActive?.id ?? geo.features[0]?.id ?? null);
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
        if (err instanceof DOMException && err.name === "AbortError") return;
        setErrorProblem(toProblemDetail(err, "Gagal Memuat Data Posko", "/api/v1/missions"));
      } finally {
        setIsLoading(false);
      }
    },
    [loadMissionDetails]
  );

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  // Background polling (every 15s) so newly ingested RPi 5 microSD flights appear automatically
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "visible") return;
      Promise.allSettled([apiClient.getSystemHealth(), apiClient.listMissions(50)]).then(
        ([hRes, mRes]) => {
          if (hRes.status === "fulfilled") setHealth(hRes.value);
          if (mRes.status === "fulfilled") setMissions(mRes.value.items);
        }
      );
    }, 15_000);
    return () => window.clearInterval(timer);
  }, []);

  const handleOpenHealthInspector = async () => {
    setIsHealthModalOpen(true);
    try {
      const [hRes, qRes] = await Promise.all([
        apiClient.getSystemHealth(),
        apiClient.getSyncQueue(15),
      ]);
      setHealth(hRes);
      setQueueItems(qRes.items);
    } catch {
      // Non-fatal inside inspector modal
    }
  };

  const handleSelectMission = async (missionId: string) => {
    missionAbortRef.current?.abort();
    const controller = new AbortController();
    missionAbortRef.current = controller;

    setSelectedMissionId(missionId);
    setConfirmDeleteId(null);
    setIsLoading(true);
    setErrorProblem(null);
    try {
      await loadMissionDetails(missionId, controller.signal);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setErrorProblem(
        toProblemDetail(err, "Gagal Memuat Misi", `/api/v1/missions/${missionId}/geojson`)
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleSimulateIngest = async () => {
    setIsSimulating(true);
    setErrorProblem(null);
    try {
      const created = await apiClient.simulateIngest(
        "Koridor Lembah Anai, Sumatera Barat",
        4,
        "galodo_event"
      );
      await refreshAll(created.mission_id);
      setToastMessage("Misi simulasi Lembah Anai selesai diproses.");
    } catch (err) {
      setErrorProblem(
        toProblemDetail(err, "Gagal Menjalankan Simulasi", "/api/v1/missions/simulate-ingest")
      );
    } finally {
      setIsSimulating(false);
    }
  };

  const handleUploadSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!uploadVideoFile || !uploadSrtFile) return;
    setIsUploading(true);
    setErrorProblem(null);
    try {
      const created = await apiClient.uploadMission(
        uploadVideoFile,
        uploadSrtFile,
        uploadLocation
      );
      setIsUploadModalOpen(false);
      setUploadVideoFile(null);
      setUploadSrtFile(null);
      await refreshAll(created.mission_id);
      setToastMessage("Video drone & telemetri .SRT berhasil dipetakan.");
    } catch (err) {
      setIsUploadModalOpen(false);
      setErrorProblem(
        toProblemDetail(err, "Gagal Memproses Video Drone", "/api/v1/missions/upload")
      );
    } finally {
      setIsUploading(false);
    }
  };

  const handleDeleteMission = async (missionId: string) => {
    setIsDeleting(true);
    setErrorProblem(null);
    try {
      await apiClient.deleteMission(missionId);
      setConfirmDeleteId(null);
      await refreshAll();
      setToastMessage("Misi berhasil dihapus dari penyimpanan lokal.");
    } catch (err) {
      setErrorProblem(
        toProblemDetail(err, "Gagal Menghapus Misi", `/api/v1/missions/${missionId}`)
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDownloadArtifact = async (kind: "pdf" | "zip" | "geojson", missionId: string) => {
    setDownloadingKey(kind);
    setErrorProblem(null);
    const url =
      kind === "pdf"
        ? apiClient.getSitrepPdfUrl(missionId)
        : kind === "zip"
          ? apiClient.getActiveLearningZipUrl(missionId)
          : `/api/v1/missions/${encodeURIComponent(missionId)}/geojson`;
    const filename =
      kind === "pdf"
        ? `sitrep_${missionId}.pdf`
        : kind === "zip"
          ? `active_learning_${missionId}.zip`
          : `hazards_${missionId}.geojson`;
    try {
      await apiClient.downloadBinaryFile(url, filename);
      setToastMessage(
        kind === "pdf"
          ? "Laporan Sitrep PDF berhasil diunduh."
          : kind === "zip"
            ? "Paket Active Learning ZIP berhasil diekspor."
            : "Berkas GeoJSON berhasil diunduh."
      );
    } catch (err) {
      setErrorProblem(
        toProblemDetail(
          err,
          kind === "pdf"
            ? "Gagal Mengunduh Sitrep PDF"
            : kind === "zip"
              ? "Gagal Ekspor Active Learning"
              : "Gagal Mengunduh GeoJSON",
          url
        )
      );
    } finally {
      setDownloadingKey(null);
    }
  };

  const handleToggleClass = useCallback((classKey: string) => {
    setVisibleClasses((prev) => ({ ...prev, [classKey]: prev[classKey] === false }));
  }, []);

  const handleOptimisticReview = async (
    polyId: string,
    verdict: "confirmed" | "rejected",
    options?: {
      correctedClass?: string | null;
      operatorNote?: string | null;
      relatedPolyIds?: string[];
    }
  ) => {
    const previous = optimisticStatus[polyId];
    setOptimisticStatus((prev) => ({ ...prev, [polyId]: verdict }));
    try {
      await apiClient.submitPolygonReview(polyId, {
        verdict,
        corrected_class: options?.correctedClass ?? null,
        operator_note: options?.operatorNote ?? null,
        is_hard_negative: verdict === "rejected" || Boolean(options?.correctedClass),
        related_poly_ids: options?.relatedPolyIds ?? [],
      });
      setToastMessage(
        verdict === "confirmed"
          ? "Temuan dikonfirmasi & tersimpan ke SQLite."
          : "Temuan ditolak & ditandai sebagai evaluasi AI."
      );
      if (selectedMissionId) {
        Promise.allSettled([
          apiClient.listMissions(50),
          apiClient.getMissionGeoJson(selectedMissionId),
        ]).then(([mRes, gRes]) => {
          if (mRes.status === "fulfilled") setMissions(mRes.value.items);
          if (gRes.status === "fulfilled") setGeojson(gRes.value);
        });
      }
    } catch (err) {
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
        toProblemDetail(
          err,
          "Gagal Menyimpan Verifikasi",
          `/api/v1/polygons/${polyId}/review`
        )
      );
    }
  };

  const activeMission = useMemo(
    () => missions.find((m) => m.mission_id === selectedMissionId) ?? null,
    [missions, selectedMissionId]
  );

  const activeReviewStatus = useCallback(
    (feature: GeoJsonFeature): ReviewStatus =>
      optimisticStatus[feature.id] ?? feature.properties.review_status,
    [optimisticStatus]
  );

  const sortedFeatures = useMemo(() => {
    const features = (geojson?.features ?? []).filter(
      (f) => visibleClasses[f.properties.hazard_class] !== false
    );
    return [...features].sort((a, b) => {
      const aRejected = activeReviewStatus(a) === "rejected" ? 1 : 0;
      const bRejected = activeReviewStatus(b) === "rejected" ? 1 : 0;
      if (aRejected !== bRejected) return aRejected - bRejected;
      const roadDiff = Number(b.properties.intersects_road) - Number(a.properties.intersects_road);
      if (roadDiff !== 0) return roadDiff;
      const prioA = PRIORITY_BY_CLASS[a.properties.hazard_class] ?? 99;
      const prioB = PRIORITY_BY_CLASS[b.properties.hazard_class] ?? 99;
      if (prioA !== prioB) return prioA - prioB;
      return b.properties.area_m2 - a.properties.area_m2;
    });
  }, [geojson, visibleClasses, activeReviewStatus]);

  const selectedFeature: GeoJsonFeature | null = useMemo(() => {
    if (!selectedFeatureId || !geojson) return null;
    return geojson.features.find((f) => f.id === selectedFeatureId) ?? null;
  }, [geojson, selectedFeatureId]);

  const selectedKeyframe: KeyframeItem | null = useMemo(() => {
    if (!selectedFeature) return null;
    return keyframes.find((k) => k.frame_id === selectedFeature.properties.frame_id) ?? null;
  }, [keyframes, selectedFeature]);

  const triageSummary = useMemo(() => {
    const allFeatures = geojson?.features ?? [];
    const totalZones = allFeatures.length;
    let reviewed = 0;
    for (const f of allFeatures) {
      if (activeReviewStatus(f) !== "pending") reviewed += 1;
    }
    const pct = totalZones > 0 ? Math.round((reviewed / totalZones) * 100) : 0;
    const isHighAlert =
      (activeMission?.blocked_roads_count ?? 0) > 0 ||
      (activeMission?.total_flood_m2 ?? 0) >= 500 ||
      (activeMission?.total_landslide_m2 ?? 0) >= 500;
    return { totalZones, reviewed, pct, isHighAlert };
  }, [geojson, activeMission, activeReviewStatus]);

  const isFieldMode = health?.app_env === "rpi_field";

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
          {/* View Tab Switcher */}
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
              className={`min-h-[34px] rounded px-3 py-1 font-medium transition ${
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
              className={`min-h-[34px] rounded px-3 py-1 font-medium transition ${
                activeTab === "before_after"
                  ? "bg-tealaction text-white"
                  : "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
              }`}
            >
              Before–After
            </button>
          </div>

          {/* Clickable Live Edge System Health Badge */}
          <button
            type="button"
            onClick={() => void handleOpenHealthInspector()}
            aria-label="Status Sistem Edge"
            title="Klik untuk inspeksi kesehatan perangkat & antrean Store-and-Forward"
            className="inline-flex min-h-[34px] items-center gap-1.5 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs font-medium hover:bg-slate-200 dark:border-posko-border dark:bg-posko-bg dark:hover:bg-slate-800"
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
          </button>

          {health ? (
            <button
              type="button"
              onClick={() => void handleOpenHealthInspector()}
              title="Antrean Store-and-Forward Offline SQLite"
              className="hidden min-h-[34px] items-center gap-1 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs tabular-nums hover:bg-slate-200 dark:border-posko-border dark:bg-posko-bg dark:hover:bg-slate-800 md:inline-flex"
            >
              <Database className="h-3.5 w-3.5 text-tealaction dark:text-teal-400" aria-hidden="true" />
              <span>Antrean: {health.sync_queue.pending}</span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={() => setIsUploadModalOpen(true)}
            disabled={isUploading || isSimulating}
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-tealaction bg-tealaction/10 px-3 py-1.5 text-xs font-medium text-tealaction transition hover:bg-tealaction hover:text-white disabled:opacity-60 dark:text-teal-300"
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Unggah Video</span>
          </button>

          {!isFieldMode ? (
            <button
              type="button"
              onClick={handleSimulateIngest}
              disabled={isSimulating || isUploading}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md bg-tealaction px-3 py-1.5 text-xs font-medium text-white transition hover:bg-tealaction-hover focus:outline-none focus:ring-2 focus:ring-teal-500 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{isSimulating ? "Memproses..." : "Simulasi Lembah Anai"}</span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={() => setIsDark((prev) => !prev)}
            aria-label={isDark ? "Ubah ke Mode Sunlight" : "Ubah ke Mode Posko Gelap"}
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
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

      {/* Main Layout */}
      {activeTab === "before_after" ? (
        <main className="flex-1 overflow-hidden">
          <Suspense fallback={<MissionSkeleton stageLabel="Memuat Modul Before–After..." />}>
            <BeforeAfterPage missions={missions} currentMissionId={selectedMissionId} />
          </Suspense>
        </main>
      ) : (
        <main className="grid flex-1 grid-cols-1 lg:grid-cols-10 lg:overflow-hidden">
          <div className="lg:col-span-7 lg:h-full">
            <OfflineHazardMap
              geojson={geojson}
              keyframes={keyframes}
              roadsGeoJson={roadsGeoJson}
              basemapInfo={basemapInfo}
              selectedPolyId={selectedFeatureId}
              visibleClasses={visibleClasses}
              isDark={isDark}
              onToggleClass={handleToggleClass}
              onSelectFeature={(feat) => setSelectedFeatureId(feat.id)}
            />
          </div>

          <aside
            aria-label="Panel Ringkasan Misi & Verifikasi"
            className="flex flex-col bg-white dark:bg-posko-surface lg:col-span-3 lg:h-full lg:overflow-y-auto"
          >
            {toastMessage ? (
              <div
                role="status"
                className="mx-4 mt-3 flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-2 text-xs font-medium text-emerald-800 dark:text-emerald-200"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{toastMessage}</span>
              </div>
            ) : null}

            {errorProblem ? (
              <div className="p-4">
                <ErrorBannerRfc7807 problem={errorProblem} onRetry={() => void refreshAll()} />
              </div>
            ) : isLoading || isSimulating || isUploading ? (
              <MissionSkeleton
                stageLabel={
                  isUploading
                    ? "Memproses Video Drone & Telemetri .SRT..."
                    : isSimulating
                      ? "Menjalankan Pipeline Edge Simulasi..."
                      : "Memuat Peta & Zona Misi..."
                }
              />
            ) : missions.length === 0 ? (
              <div className="p-4">
                <EmptyMissionState onSimulate={handleSimulateIngest} isSimulating={isSimulating} />
              </div>
            ) : (
              <div className="flex flex-col gap-3.5 p-4">
                {/* Mission Selector + Video & Delete Controls */}
                <div>
                  <div className="mb-1 flex items-center justify-between gap-2">
                    <label
                      htmlFor="mission-select"
                      className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400"
                    >
                      Misi Survei Aktif
                    </label>
                    {activeMission ? (
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                            activeMission.is_simulation
                              ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                              : "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                          }`}
                        >
                          {activeMission.is_simulation ? "Data Simulasi" : "Rekaman Drone"}
                        </span>
                        <button
                          type="button"
                          onClick={() => setIsVideoModalOpen(true)}
                          title="Putar video drone misi ini"
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-1.5 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-posko-border dark:text-slate-300 dark:hover:bg-slate-800"
                        >
                          <Film className="h-3 w-3" aria-hidden="true" />
                          Video
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setConfirmDeleteId((prev) =>
                              prev === activeMission.mission_id ? null : activeMission.mission_id
                            )
                          }
                          title="Hapus misi ini"
                          aria-label="Hapus misi aktif"
                          className="inline-flex items-center rounded border border-slate-300 p-1 text-slate-500 hover:border-red-400 hover:text-red-600 dark:border-posko-border dark:text-slate-400 dark:hover:text-red-400"
                        >
                          <Trash2 className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </div>
                    ) : null}
                  </div>

                  <select
                    id="mission-select"
                    value={selectedMissionId ?? ""}
                    onChange={(e) => void handleSelectMission(e.target.value)}
                    className="min-h-[40px] w-full rounded-md border border-slate-300 bg-slate-50 px-2.5 py-2 text-sm font-medium text-slate-900 focus:border-tealaction focus:outline-none dark:border-posko-border dark:bg-posko-bg dark:text-slate-100"
                  >
                    {missions.map((m) => {
                      const timeTag = formatWibShort(m.ingested_at);
                      return (
                        <option key={m.mission_id} value={m.mission_id}>
                          {m.is_simulation ? "[Sim]" : "[Drone]"} {m.name}
                          {timeTag ? ` · ${timeTag}` : ""}
                        </option>
                      );
                    })}
                  </select>

                  {confirmDeleteId && activeMission ? (
                    <div className="mt-2 flex items-center justify-between gap-2 rounded-md border border-red-400/50 bg-red-50 px-2.5 py-1.5 text-xs text-red-900 dark:bg-red-950/40 dark:text-red-200">
                      <span>Hapus permanen misi ini?</span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          disabled={isDeleting}
                          onClick={() => void handleDeleteMission(activeMission.mission_id)}
                          className="rounded bg-red-600 px-2 py-1 font-medium text-white hover:bg-red-700"
                        >
                          {isDeleting ? "Menghapus..." : "Ya, Hapus"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="rounded border border-slate-300 px-2 py-1 dark:border-posko-border"
                        >
                          Batal
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {activeMission ? (
                    <p
                      title={activeMission.location_name}
                      className="mt-1 truncate text-xs text-slate-600 dark:text-slate-400"
                    >
                      Lokasi: {activeMission.location_name}
                    </p>
                  ) : null}
                </div>

                {/* Executive Triage Summary Banner */}
                {activeMission ? (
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
                      <span className="tabular-nums text-[11px] opacity-85">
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
                ) : null}

                {/* 3 Core Disaster Metrics (deduplicated UTM 47S area) */}
                {activeMission ? (
                  <div className="grid grid-cols-3 gap-2">
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
                      <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                        Banjir / Galodo
                      </div>
                      <div className="mt-1 text-sm font-semibold tabular-nums text-hazard-flood">
                        {formatArea(activeMission.total_flood_m2)}
                      </div>
                      <div className="text-[10px] tabular-nums text-slate-500">
                        {(activeMission.total_flood_m2 / 10_000).toFixed(2)} Ha · Aktif
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
                      <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                        Longsor
                      </div>
                      <div className="mt-1 text-sm font-semibold tabular-nums text-hazard-landslide">
                        {formatArea(activeMission.total_landslide_m2)}
                      </div>
                      <div className="text-[10px] tabular-nums text-slate-500">
                        {(activeMission.total_landslide_m2 / 10_000).toFixed(2)} Ha · Aktif
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-posko-border dark:bg-posko-bg">
                      <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                        Jalan Putus
                      </div>
                      <div className="mt-1 text-sm font-semibold tabular-nums text-hazard-debris">
                        {activeMission.blocked_roads_count} ruas
                      </div>
                      <div className="text-[10px] text-slate-500">Overlay OSM</div>
                    </div>
                  </div>
                ) : null}

                {/* Offline Sitrep PDF, Active Learning ZIP & GeoJSON Export */}
                {activeMission ? (
                  <div className="grid grid-cols-3 gap-1.5">
                    <button
                      type="button"
                      disabled={downloadingKey !== null}
                      onClick={() => void handleDownloadArtifact("pdf", activeMission.mission_id)}
                      className="inline-flex min-h-[38px] items-center justify-center gap-1 rounded-md border border-tealaction bg-tealaction/10 px-2 py-1.5 text-[11px] font-medium text-tealaction transition hover:bg-tealaction hover:text-white disabled:opacity-60 dark:text-teal-300"
                    >
                      <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{downloadingKey === "pdf" ? "PDF..." : "Unduh Sitrep PDF"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={downloadingKey !== null}
                      onClick={() => void handleDownloadArtifact("zip", activeMission.mission_id)}
                      className="inline-flex min-h-[38px] items-center justify-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-[11px] font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-60 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{downloadingKey === "zip" ? "ZIP..." : "Ekspor Active Learning"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={downloadingKey !== null}
                      onClick={() => void handleDownloadArtifact("geojson", activeMission.mission_id)}
                      title="Unduh file GeoJSON standar untuk QGIS / BPBD"
                      className="inline-flex min-h-[38px] items-center justify-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-[11px] font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-60 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      <FileJson className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{downloadingKey === "geojson" ? "..." : "GeoJSON"}</span>
                    </button>
                  </div>
                ) : null}

                {/* Selected Polygon Evidence & HITL Review */}
                {selectedFeature ? (
                  <PolygonEvidenceCard
                    feature={selectedFeature}
                    keyframe={selectedKeyframe}
                    reviewStatus={activeReviewStatus(selectedFeature)}
                    onSubmitReview={handleOptimisticReview}
                  />
                ) : null}

                {/* Priority-Sorted Findings List (synced with map layer filters) */}
                <PriorityFindingsList
                  features={sortedFeatures}
                  selectedFeatureId={selectedFeatureId}
                  getReviewStatus={activeReviewStatus}
                  onSelectFeature={setSelectedFeatureId}
                />
              </div>
            )}
          </aside>
        </main>
      )}

      {/* Upload Real Drone Video + .SRT Modal */}
      {isUploadModalOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Unggah Rekaman Video Drone dan Telemetri SRT"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
          onClick={() => setIsUploadModalOpen(false)}
        >
          <form
            onSubmit={(e) => void handleUploadSubmit(e)}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-xl border border-slate-300 bg-white p-5 shadow-xl dark:border-posko-border dark:bg-posko-surface"
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-posko-border">
              <h2 className="text-sm font-semibold">Unggah Video Drone DJI + Telemetri (.SRT)</h2>
              <button
                type="button"
                onClick={() => setIsUploadModalOpen(false)}
                aria-label="Tutup modal unggah"
                className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 space-y-3 text-xs">
              <div>
                <label htmlFor="upload-location" className="mb-1 block font-medium">
                  Nama Lokasi / Koridor Survei
                </label>
                <input
                  id="upload-location"
                  type="text"
                  required
                  minLength={3}
                  maxLength={160}
                  value={uploadLocation}
                  onChange={(e) => setUploadLocation(e.target.value)}
                  className="w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-2 text-xs dark:border-posko-border dark:bg-posko-bg"
                />
              </div>

              <div>
                <label htmlFor="upload-video" className="mb-1 block font-medium">
                  File Video Drone (.MP4 / .MOV / .AVI)
                </label>
                <input
                  id="upload-video"
                  type="file"
                  required
                  accept=".mp4,.mov,.avi,video/*"
                  onChange={(e) => setUploadVideoFile(e.target.files?.[0] ?? null)}
                  className="w-full rounded-md border border-slate-300 bg-slate-50 p-2 text-xs dark:border-posko-border dark:bg-posko-bg"
                />
              </div>

              <div>
                <label htmlFor="upload-srt" className="mb-1 block font-medium">
                  File Telemetri GPS Pendamping (.SRT)
                </label>
                <input
                  id="upload-srt"
                  type="file"
                  required
                  accept=".srt"
                  onChange={(e) => setUploadSrtFile(e.target.files?.[0] ?? null)}
                  className="w-full rounded-md border border-slate-300 bg-slate-50 p-2 text-xs dark:border-posko-border dark:bg-posko-bg"
                />
              </div>

              <p className="rounded bg-slate-100 p-2 text-[11px] text-slate-600 dark:bg-posko-bg dark:text-slate-400">
                Pastikan fitur <strong>Video Captions (.SRT)</strong> aktif pada aplikasi DJI Fly agar koordinat GPS & ketinggian per detik terbaca otomatis.
              </p>
            </div>

            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsUploadModalOpen(false)}
                className="rounded-md border border-slate-300 px-3 py-2 text-xs font-medium dark:border-posko-border"
              >
                Batal
              </button>
              <button
                type="submit"
                disabled={!uploadVideoFile || !uploadSrtFile || isUploading}
                className="inline-flex items-center gap-1.5 rounded-md bg-tealaction px-4 py-2 text-xs font-medium text-white hover:bg-tealaction-hover disabled:opacity-60"
              >
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                {isUploading ? "Memproses..." : "Proses ke Peta"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Mission Video Player Modal */}
      {isVideoModalOpen && activeMission ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Pemutar Video Drone Misi"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-sm"
          onClick={() => setIsVideoModalOpen(false)}
        >
          <div
            className="w-full max-w-3xl overflow-hidden rounded-xl border border-slate-700 bg-slate-900"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-slate-700 px-4 py-2.5 text-xs text-slate-200">
              <span className="font-semibold">
                Rekaman Udara: {activeMission.name} ({activeMission.location_name})
              </span>
              <button
                type="button"
                onClick={() => setIsVideoModalOpen(false)}
                aria-label="Tutup pemutar video"
                className="rounded p-1 text-slate-300 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <video
              controls
              autoPlay
              src={apiClient.getMissionVideoUrl(activeMission.mission_id)}
              className="max-h-[75vh] w-full bg-black"
            />
          </div>
        </div>
      ) : null}

      {/* System Health & Store-and-Forward Queue Inspector Modal */}
      {isHealthModalOpen && health ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Inspeksi Kesehatan Perangkat dan Antrean Offline"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
          onClick={() => setIsHealthModalOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-xl border border-slate-300 bg-white p-5 shadow-xl dark:border-posko-border dark:bg-posko-surface"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-posko-border">
              <h2 className="text-sm font-semibold">
                Status Perangkat Edge & Antrean Store-and-Forward
              </h2>
              <button
                type="button"
                onClick={() => setIsHealthModalOpen(false)}
                aria-label="Tutup inspeksi perangkat"
                className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
                <div className="text-slate-500">Backend Inferensi</div>
                <div className="font-mono font-semibold">{health.inference_backend.toUpperCase()}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
                <div className="text-slate-500">RAM Proses / SSD Bebas</div>
                <div className="font-mono font-semibold tabular-nums">
                  {health.telemetry.ram_used_mb.toFixed(1)} MB · {health.telemetry.ssd_free_gb.toFixed(1)} GB
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
                <div className="text-slate-500">Suhu CPU / NPU</div>
                <div className="font-mono font-semibold tabular-nums">
                  {health.telemetry.cpu_temp_c !== null ? `${health.telemetry.cpu_temp_c}°C` : "N/A (Laptop)"}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
                <div className="text-slate-500">Antrean Sinkronisasi</div>
                <div className="font-mono font-semibold tabular-nums">
                  {health.sync_queue.pending} menunggu · {health.sync_queue.sent} terkirim
                </div>
              </div>
            </div>

            <div className="mt-3">
              <h3 className="mb-1.5 text-xs font-semibold text-slate-600 dark:text-slate-400">
                Paket Ringkas SQLite (&lt; 50 KB / Insiden)
              </h3>
              {queueItems.length === 0 ? (
                <p className="text-xs text-slate-500">Antrean sinkronisasi kosong.</p>
              ) : (
                <ul className="max-h-44 space-y-1 overflow-y-auto text-[11px]">
                  {queueItems.map((q) => (
                    <li
                      key={q.id}
                      className="flex items-center justify-between rounded border border-slate-200 px-2.5 py-1.5 dark:border-posko-border"
                    >
                      <span className="font-mono">
                        #{q.id} · {q.topic} ({q.payload_size_bytes} B)
                      </span>
                      <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-medium text-amber-700 dark:text-amber-300">
                        {q.status}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
