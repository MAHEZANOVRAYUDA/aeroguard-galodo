import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Film, Trash2 } from "lucide-react";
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
import { MissionMetricsBar } from "../features/mission/MissionMetricsBar";
import { PriorityFindingsList } from "../features/mission/PriorityFindingsList";
import { TopHeader } from "../features/mission/TopHeader";
import { UploadMissionModal } from "../features/mission/UploadMissionModal";
import { VideoPlayerModal } from "../features/mission/VideoPlayerModal";
import { PolygonEvidenceCard } from "../features/review/PolygonEvidenceCard";
import { HealthInspectorModal } from "../features/system/HealthInspectorModal";
import { OperatorAuthModal } from "../features/system/OperatorAuthModal";
import {
  ApiProblemClientError,
  apiClient,
  type AuthStatus,
  type SyncQueueItem,
} from "../shared/api/client";
import {
  EmptyMissionState,
  ErrorBannerRfc7807,
  MissionSkeleton,
} from "../shared/ui/UiStates";
import { ErrorBoundary } from "../shared/ui/ErrorBoundary";

const BeforeAfterPage = lazy(() => import("./BeforeAfterPage"));

const PRIORITY_BY_CLASS: Record<string, number> = Object.fromEntries(
  HAZARD_CLASSES.map((c) => [c.key, c.priority])
);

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
  const [isDark, setIsDark] = useState<boolean>(() => {
    try {
      const saved = window.localStorage.getItem("aeroguard_theme");
      if (saved === "light") return false;
      if (saved === "dark") return true;
    } catch {
      // Ignore storage access errors in restricted/offline WebViews
    }
    return true;
  });
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [missions, setMissions] = useState<MissionSummary[]>([]);
  const [selectedMissionId, setSelectedMissionId] = useState<string | null>(null);
  const [geojson, setGeojson] = useState<GeoJsonFeatureCollection | null>(null);
  const [keyframes, setKeyframes] = useState<KeyframeItem[]>([]);
  const [roadsGeoJson, setRoadsGeoJson] = useState<GeoJSON.FeatureCollection | null>(null);
  const [basemapInfo, setBasemapInfo] = useState<BasemapInfo | null>(null);
  const [selectedFeatureId, setSelectedFeatureId] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isSwitchingMission, setIsSwitchingMission] = useState(false);
  const [isSimulating, setIsSimulating] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<"pdf" | "zip" | "geojson" | "csv" | null>(
    null
  );
  const [errorProblem, setErrorProblem] = useState<ProblemDetail | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [optimisticStatus, setOptimisticStatus] = useState<Record<string, ReviewStatus>>({});
  const [isEditingGeometry, setIsEditingGeometry] = useState(false);
  const [visibleClasses, setVisibleClasses] = useState<Record<string, boolean>>({
    flood_galodo: true,
    landslide_scar: true,
    debris_blocked_road: true,
    affected_structure: true,
    normal_water: true,
  });

  // Modals
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [uploadProgressPct, setUploadProgressPct] = useState<number | null>(null);
  const [uploadErrorProblem, setUploadErrorProblem] = useState<ProblemDetail | null>(null);
  const [isVideoModalOpen, setIsVideoModalOpen] = useState(false);
  const [isHealthModalOpen, setIsHealthModalOpen] = useState(false);
  const [isHealthLoading, setIsHealthLoading] = useState(false);
  const [healthErrorProblem, setHealthErrorProblem] = useState<ProblemDetail | null>(null);
  const [queueItems, setQueueItems] = useState<SyncQueueItem[]>([]);
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [isAuthSubmitting, setIsAuthSubmitting] = useState(false);
  const [authErrorProblem, setAuthErrorProblem] = useState<ProblemDetail | null>(null);

  const missionAbortRef = useRef<AbortController | null>(null);
  const selectedMissionIdRef = useRef<string | null>(selectedMissionId);
  selectedMissionIdRef.current = selectedMissionId;

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
    try {
      window.localStorage.setItem("aeroguard_theme", isDark ? "dark" : "light");
    } catch {
      // Non-fatal
    }
  }, [isDark]);

  useEffect(() => {
    if (!toastMessage) return;
    const timer = window.setTimeout(() => setToastMessage(null), 3200);
    return () => window.clearTimeout(timer);
  }, [toastMessage]);

  // Load static offline GIS context (OSM roads, PMTiles availability & optional operator PIN auth status) once
  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([
      apiClient.getBasemapInfo(controller.signal),
      apiClient.getOfflineRoads(controller.signal),
      apiClient.getAuthStatus(controller.signal),
    ]).then(([infoRes, roadsRes, authRes]) => {
      if (infoRes.status === "fulfilled") setBasemapInfo(infoRes.value);
      if (roadsRes.status === "fulfilled") setRoadsGeoJson(roadsRes.value);
      if (authRes.status === "fulfilled") setAuthStatus(authRes.value);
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
    let pollController: AbortController | null = null;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "visible") return;
      pollController?.abort();
      pollController = new AbortController();
      const { signal } = pollController;
      Promise.allSettled([
        apiClient.getSystemHealth(signal),
        apiClient.listMissions(50, signal),
      ]).then(([hRes, mRes]) => {
        if (signal.aborted) return;
        if (hRes.status === "fulfilled") {
          setHealth(hRes.value);
        } else {
          setHealth((prev) => (prev ? { ...prev, status: "OFFLINE" } : prev));
        }
        if (mRes.status === "fulfilled") {
          setMissions(mRes.value.items);
          if (!selectedMissionIdRef.current && mRes.value.items.length > 0) {
            const firstId = mRes.value.items[0].mission_id;
            setSelectedMissionId(firstId);
            void loadMissionDetails(firstId).catch(() => undefined);
          }
        }
      });
    }, 15_000);
    return () => {
      window.clearInterval(timer);
      pollController?.abort();
    };
  }, [loadMissionDetails]);

  const loadHealthInspector = useCallback(async () => {
    setIsHealthLoading(true);
    setHealthErrorProblem(null);
    try {
      const [hRes, qRes] = await Promise.all([
        apiClient.getSystemHealth(),
        apiClient.getSyncQueue(15),
      ]);
      setHealth(hRes);
      setQueueItems(qRes.items);
    } catch (err) {
      setHealthErrorProblem(
        toProblemDetail(err, "Gagal Memuat Status Perangkat", "/api/v1/system/health")
      );
    } finally {
      setIsHealthLoading(false);
    }
  }, []);

  const handleOpenHealthInspector = async () => {
    setIsHealthModalOpen(true);
    await loadHealthInspector();
  };

  useEffect(() => {
    setOptimisticStatus({});
  }, [selectedMissionId]);

  const handleSelectMission = async (missionId: string) => {
    missionAbortRef.current?.abort();
    const controller = new AbortController();
    missionAbortRef.current = controller;

    setSelectedMissionId(missionId);
    setConfirmDeleteId(null);
    setIsSwitchingMission(true);
    setErrorProblem(null);
    try {
      await loadMissionDetails(missionId, controller.signal);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setErrorProblem(
        toProblemDetail(err, "Gagal Memuat Misi", `/api/v1/missions/${missionId}/geojson`)
      );
    } finally {
      setIsSwitchingMission(false);
    }
  };

  const handleSubmitOperatorPin = async (pin: string): Promise<boolean> => {
    setIsAuthSubmitting(true);
    setAuthErrorProblem(null);
    try {
      const next = await apiClient.loginOperator(pin);
      setAuthStatus(next);
      setIsAuthModalOpen(false);
      setToastMessage("Akses Operator Posko aktif.");
      return true;
    } catch (err) {
      setAuthErrorProblem(toProblemDetail(err, "PIN Operator Salah", "/api/v1/auth/login"));
      return false;
    } finally {
      setIsAuthSubmitting(false);
    }
  };

  const handleLogoutOperator = async () => {
    try {
      const next = await apiClient.logoutOperator();
      setAuthStatus(next);
      setToastMessage("Sesi Operator Posko dikunci.");
    } catch {
      // Non-fatal
    }
  };

  const maybePromptAuth = useCallback((err: unknown): boolean => {
    if (err instanceof ApiProblemClientError && err.problem.status === 401) {
      setAuthStatus({ auth_required: true, authenticated: false });
      setIsAuthModalOpen(true);
      return true;
    }
    return false;
  }, []);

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
      maybePromptAuth(err);
      setErrorProblem(
        toProblemDetail(err, "Gagal Menjalankan Simulasi", "/api/v1/missions/simulate-ingest")
      );
    } finally {
      setIsSimulating(false);
    }
  };

  const handleUploadSubmit = async (
    videoFile: File,
    srtFile: File,
    locationName: string
  ): Promise<boolean> => {
    setIsUploading(true);
    setUploadProgressPct(0);
    setUploadErrorProblem(null);
    try {
      const created = await apiClient.uploadMission(
        videoFile,
        srtFile,
        locationName,
        (pct) => setUploadProgressPct(pct)
      );
      setIsUploadModalOpen(false);
      await refreshAll(created.mission_id);
      setToastMessage("Video drone & telemetri .SRT berhasil dipetakan.");
      return true;
    } catch (err) {
      maybePromptAuth(err);
      // Keep modal open so operator sees inline RFC 7807 error without losing selected files
      setUploadErrorProblem(
        toProblemDetail(err, "Gagal Memproses Video Drone", "/api/v1/missions/upload")
      );
      return false;
    } finally {
      setIsUploading(false);
      setUploadProgressPct(null);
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
      maybePromptAuth(err);
      setErrorProblem(
        toProblemDetail(err, "Gagal Menghapus Misi", `/api/v1/missions/${missionId}`)
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDeleteAllSimulations = async () => {
    setIsDeleting(true);
    setErrorProblem(null);
    try {
      const res = await apiClient.deleteAllSimulations();
      setConfirmDeleteId(null);
      await refreshAll();
      setToastMessage(`${res.deleted_count} misi simulasi berhasil dibersihkan.`);
    } catch (err) {
      maybePromptAuth(err);
      setErrorProblem(
        toProblemDetail(err, "Gagal Membersihkan Simulasi", "/api/v1/missions/simulations")
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDownloadArtifact = async (
    kind: "pdf" | "zip" | "geojson" | "csv",
    missionId: string
  ) => {
    setDownloadingKey(kind);
    setErrorProblem(null);
    const url =
      kind === "pdf"
        ? apiClient.getSitrepPdfUrl(missionId)
        : kind === "zip"
          ? apiClient.getActiveLearningZipUrl(missionId)
          : kind === "csv"
            ? apiClient.getMetricsCsvUrl(missionId)
            : `/api/v1/missions/${encodeURIComponent(missionId)}/geojson`;
    const filename =
      kind === "pdf"
        ? `sitrep_${missionId}.pdf`
        : kind === "zip"
          ? `active_learning_${missionId}.zip`
          : kind === "csv"
            ? `metrics_${missionId}.csv`
            : `hazards_${missionId}.geojson`;
    try {
      await apiClient.downloadBinaryFile(url, filename);
      setToastMessage(
        kind === "pdf"
          ? "Laporan Sitrep PDF berhasil diunduh."
          : kind === "zip"
            ? "Paket Active Learning ZIP berhasil diekspor."
            : kind === "csv"
              ? "Tabel metrik ilmiah CSV berhasil diunduh."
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
              : kind === "csv"
                ? "Gagal Mengunduh CSV"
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
        const reviewedMissionId = selectedMissionId;
        Promise.allSettled([
          apiClient.listMissions(50),
          apiClient.getMissionGeoJson(reviewedMissionId),
        ]).then(([mRes, gRes]) => {
          if (mRes.status === "fulfilled") setMissions(mRes.value.items);
          if (
            gRes.status === "fulfilled" &&
            selectedMissionIdRef.current === reviewedMissionId
          ) {
            setGeojson(gRes.value);
            const serverFeature = gRes.value.features.find((f) => f.id === polyId);
            if (!serverFeature || serverFeature.properties.review_status === verdict) {
              setOptimisticStatus((prev) => {
                const next = { ...prev };
                delete next[polyId];
                return next;
              });
            }
          }
        });
      }
    } catch (err) {
      maybePromptAuth(err);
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
  const simCount = useMemo(() => missions.filter((m) => m.is_simulation).length, [missions]);

  // Fast HITL keyboard shortcuts (ArrowUp/ArrowDown to step zones, C=Confirm, R=Reject)
  const handleOptimisticReviewRef = useRef(handleOptimisticReview);
  handleOptimisticReviewRef.current = handleOptimisticReview;
  useEffect(() => {
    const anyModalOpen =
      isUploadModalOpen || isVideoModalOpen || isHealthModalOpen || isAuthModalOpen;
    if (activeTab !== "map" || anyModalOpen || sortedFeatures.length === 0) return;

    const handleKeyDown = (ev: KeyboardEvent) => {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      const target = ev.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }

      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        const curIdx = sortedFeatures.findIndex((f) => f.id === selectedFeatureId);
        const delta = ev.key === "ArrowDown" ? 1 : -1;
        const nextIdx =
          curIdx === -1
            ? 0
            : (curIdx + delta + sortedFeatures.length) % sortedFeatures.length;
        setSelectedFeatureId(sortedFeatures[nextIdx].id);
        return;
      }

      if ((ev.key === "c" || ev.key === "C" || ev.key === "r" || ev.key === "R") && selectedFeature) {
        ev.preventDefault();
        const verdict = ev.key.toLowerCase() === "c" ? "confirmed" : "rejected";
        void handleOptimisticReviewRef.current(selectedFeature.id, verdict, {
          relatedPolyIds: selectedFeature.properties.member_poly_ids ?? [],
        });
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    activeTab,
    isUploadModalOpen,
    isVideoModalOpen,
    isHealthModalOpen,
    isAuthModalOpen,
    sortedFeatures,
    selectedFeatureId,
    selectedFeature,
  ]);

  return (
    <div className="flex min-h-screen flex-col bg-sunlight-bg text-slate-900 dark:bg-posko-bg dark:text-slate-100 lg:h-screen lg:overflow-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-tealaction focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Lewati ke konten utama
      </a>
      <TopHeader
        activeTab={activeTab}
        onChangeTab={setActiveTab}
        isDark={isDark}
        onToggleTheme={() => setIsDark((prev) => !prev)}
        health={health}
        authStatus={authStatus}
        isFieldMode={isFieldMode}
        isUploading={isUploading}
        isSimulating={isSimulating}
        onOpenHealth={() => void handleOpenHealthInspector()}
        onOpenUpload={() => setIsUploadModalOpen(true)}
        onSimulate={() => void handleSimulateIngest()}
        onOpenAuth={() => setIsAuthModalOpen(true)}
        onLogout={() => void handleLogoutOperator()}
      />

      {/* Main Layout */}
      {activeTab === "before_after" ? (
        <main id="main-content" className="flex-1 overflow-hidden">
          <ErrorBoundary fallbackTitle="Modul Before–After mengalami gangguan">
            <Suspense fallback={<MissionSkeleton stageLabel="Memuat Modul Before–After..." />}>
              <BeforeAfterPage missions={missions} currentMissionId={selectedMissionId} />
            </Suspense>
          </ErrorBoundary>
        </main>
      ) : (
        <main id="main-content" className="grid flex-1 grid-cols-1 lg:grid-cols-10 lg:overflow-hidden">
          <div className="lg:col-span-7 lg:h-full">
            <OfflineHazardMap
              geojson={geojson}
              keyframes={keyframes}
              roadsGeoJson={roadsGeoJson}
              basemapInfo={basemapInfo}
              selectedPolyId={selectedFeatureId}
              selectedFrameId={selectedKeyframe?.frame_id ?? null}
              visibleClasses={visibleClasses}
              isDark={isDark}
              isEditingGeometry={isEditingGeometry}
              onToggleClass={handleToggleClass}
              onSelectFeature={(feat) => {
                setIsEditingGeometry(false);
                setSelectedFeatureId(feat.id);
              }}
              onSaveGeometry={async (polyId, coordinates) => {
                if (!selectedMissionId) return;
                const targetFeat = geojson?.features.find((f) => f.id === polyId);
                const members = targetFeat?.properties.member_poly_ids ?? [];
                const rawId = members[0] ?? polyId;
                const relatedIds = members.slice(1);
                try {
                  const res = await apiClient.updatePolygonGeometry(rawId, coordinates, relatedIds);
                  const [freshGeo, missionList] = await Promise.all([
                    apiClient.getMissionGeoJson(selectedMissionId),
                    apiClient.listMissions(),
                  ]);
                  setGeojson(freshGeo);
                  setMissions(missionList.items);
                  setIsEditingGeometry(false);
                  setToastMessage(
                    `Batas poligon diperbarui (${res.area_m2.toFixed(1)} m² · UTM 47S).`
                  );
                } catch (err) {
                  setErrorProblem(
                    err instanceof ApiProblemClientError
                      ? err.problem
                      : {
                          type: "about:blank",
                          title: "Gagal Menyimpan Batas Poligon",
                          status: 500,
                          detail: "Tidak dapat memperbarui geometri poligon.",
                          instance: `/api/v1/polygons/${rawId}/geometry`,
                        }
                  );
                }
              }}
              onCancelEditGeometry={() => setIsEditingGeometry(false)}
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

            {health?.is_mvp_stub ? (
              <button
                type="button"
                onClick={() => void handleOpenHealthInspector()}
                className="mx-4 mt-3 rounded-lg border border-amber-500/50 bg-amber-50 px-3 py-2 text-left text-xs text-amber-950 transition hover:bg-amber-100 dark:bg-amber-950/40 dark:text-amber-200 dark:hover:bg-amber-950/60"
              >
                <strong>Mode Model Stub ({health.model_version ?? "MVP"}):</strong> Bobot AI belum
                dilatih di Colab — klik untuk detail <em>provenance</em>.
              </button>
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
                          className="inline-flex min-h-[36px] items-center gap-1 rounded border border-slate-300 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-posko-border dark:text-slate-300 dark:hover:bg-slate-800"
                        >
                          <Film className="h-3.5 w-3.5" aria-hidden="true" />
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
                          className="inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded border border-slate-300 p-1.5 text-slate-500 hover:border-red-400 hover:text-red-600 dark:border-posko-border dark:text-slate-400 dark:hover:text-red-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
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
                    <div className="mt-1 flex items-center justify-between gap-2 text-xs text-slate-600 dark:text-slate-400">
                      <p title={activeMission.location_name} className="truncate">
                        Lokasi: {activeMission.location_name}
                      </p>
                      {simCount >= 2 ? (
                        <button
                          type="button"
                          disabled={isDeleting}
                          onClick={() => void handleDeleteAllSimulations()}
                          className="shrink-0 font-medium text-red-600 hover:underline disabled:opacity-50 dark:text-red-400"
                        >
                          Bersihkan {simCount} Sim
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </div>

                {/* Mission-specific content (keeps mission selector pinned to prevent CLS) */}
                {isSwitchingMission ? (
                  <MissionSkeleton stageLabel="Memuat Peta & Zona Misi..." />
                ) : (
                  <>
                    {activeMission ? (
                      <MissionMetricsBar
                        mission={activeMission}
                        triageSummary={triageSummary}
                        downloadingKey={downloadingKey}
                        onDownload={(kind, id) => void handleDownloadArtifact(kind, id)}
                      />
                    ) : null}

                    {/* Selected Polygon Evidence & HITL Review */}
                    {selectedFeature ? (
                      <PolygonEvidenceCard
                        feature={selectedFeature}
                        keyframe={selectedKeyframe}
                        reviewStatus={activeReviewStatus(selectedFeature)}
                        isEditingGeometry={isEditingGeometry}
                        onToggleEditGeometry={() => setIsEditingGeometry((prev) => !prev)}
                        onSubmitReview={handleOptimisticReview}
                      />
                    ) : null}

                    {/* Priority-Sorted Findings List (synced with map layer filters) */}
                    <PriorityFindingsList
                      features={sortedFeatures}
                      selectedFeatureId={selectedFeatureId}
                      getReviewStatus={activeReviewStatus}
                      onSelectFeature={(id) => {
                        setIsEditingGeometry(false);
                        setSelectedFeatureId(id);
                      }}
                    />
                  </>
                )}
              </div>
            )}
          </aside>
        </main>
      )}

      <UploadMissionModal
        open={isUploadModalOpen}
        isUploading={isUploading}
        uploadProgressPct={uploadProgressPct}
        errorProblem={uploadErrorProblem}
        onClose={() => setIsUploadModalOpen(false)}
        onClearError={() => setUploadErrorProblem(null)}
        onSubmit={handleUploadSubmit}
      />

      <VideoPlayerModal
        open={isVideoModalOpen}
        mission={activeMission}
        onClose={() => setIsVideoModalOpen(false)}
      />

      <HealthInspectorModal
        open={isHealthModalOpen}
        health={health}
        queueItems={queueItems}
        isLoading={isHealthLoading}
        errorProblem={healthErrorProblem}
        onRetry={() => void loadHealthInspector()}
        onClose={() => setIsHealthModalOpen(false)}
      />

      <OperatorAuthModal
        open={isAuthModalOpen}
        isSubmitting={isAuthSubmitting}
        errorProblem={authErrorProblem}
        onClose={() => setIsAuthModalOpen(false)}
        onClearError={() => setAuthErrorProblem(null)}
        onSubmitPin={handleSubmitOperatorPin}
      />
    </div>
  );
}
