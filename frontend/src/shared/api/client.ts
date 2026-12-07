import type {
  BasemapInfo,
  GeoJsonFeatureCollection,
  KeyframeListResponse,
  MissionChangesResponse,
  MissionListResponse,
  ProblemDetail,
  SimulateIngestResponse,
  SystemHealth,
} from "../../entities/mission/types";

export class ApiProblemClientError extends Error {
  public readonly problem: ProblemDetail;

  constructor(problem: ProblemDetail) {
    super(problem.detail);
    this.name = "ApiProblemClientError";
    this.problem = problem;
  }
}

async function parseErrorProblem(response: Response, url: string): Promise<ProblemDetail> {
  try {
    const parsed = (await response.json()) as Partial<ProblemDetail>;
    return {
      type: parsed.type ?? "about:blank",
      title: parsed.title ?? `HTTP ${response.status}`,
      status: parsed.status ?? response.status,
      detail: parsed.detail ?? "Permintaan tidak dapat diproses oleh server lokal.",
      instance: parsed.instance ?? url,
    };
  } catch {
    return {
      type: "about:blank",
      title: `HTTP ${response.status}`,
      status: response.status,
      detail: "Respons error tidak dapat dibaca dari server lokal.",
      instance: url,
    };
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiProblemClientError({
      type: "https://aeroguard.local/problems/network-unreachable",
      title: "Server Lokal Tidak Terjangkau",
      status: 503,
      detail:
        "Tidak dapat terhubung ke layanan API lokal AEROGUARD-GALODO. Pastikan server FastAPI aktif di perangkat posko.",
      instance: url,
    });
  }

  if (!response.ok) {
    throw new ApiProblemClientError(await parseErrorProblem(response, url));
  }

  return (await response.json()) as T;
}

export interface SyncQueueItem {
  id: number;
  topic: string;
  payload_size_bytes: number;
  status: "pending" | "sent" | "failed";
  retry_count: number;
  created_at: string;
  sent_at: string | null;
}

export interface SyncQueueListResponse {
  total: number;
  items: SyncQueueItem[];
}

export const apiClient = {
  getSystemHealth(signal?: AbortSignal): Promise<SystemHealth> {
    return requestJson<SystemHealth>("/api/v1/system/health", { signal });
  },

  getSyncQueue(limit = 20, signal?: AbortSignal): Promise<SyncQueueListResponse> {
    return requestJson<SyncQueueListResponse>(`/api/v1/sync/queue?limit=${limit}`, { signal });
  },

  listMissions(limit = 50, signal?: AbortSignal): Promise<MissionListResponse> {
    return requestJson<MissionListResponse>(`/api/v1/missions?limit=${limit}`, { signal });
  },

  getMissionGeoJson(missionId: string, signal?: AbortSignal): Promise<GeoJsonFeatureCollection> {
    return requestJson<GeoJsonFeatureCollection>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/geojson`,
      { signal }
    );
  },

  getMissionKeyframes(missionId: string, signal?: AbortSignal): Promise<KeyframeListResponse> {
    return requestJson<KeyframeListResponse>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/keyframes`,
      { signal }
    );
  },

  getBasemapInfo(signal?: AbortSignal): Promise<BasemapInfo> {
    return requestJson<BasemapInfo>("/api/v1/gis/basemap-info", { signal });
  },

  getOfflineRoads(signal?: AbortSignal): Promise<GeoJSON.FeatureCollection> {
    return requestJson<GeoJSON.FeatureCollection>("/api/v1/gis/roads", { signal });
  },

  simulateIngest(
    locationName: string,
    durationSec = 4,
    scenario: "galodo_event" | "baseline" = "galodo_event"
  ): Promise<SimulateIngestResponse> {
    return requestJson<SimulateIngestResponse>("/api/v1/missions/simulate-ingest", {
      method: "POST",
      body: JSON.stringify({
        location_name: locationName,
        duration_sec: durationSec,
        fps: 5,
        scenario,
      }),
    });
  },

  async uploadMission(
    videoFile: File,
    srtFile: File,
    locationName: string
  ): Promise<SimulateIngestResponse> {
    const form = new FormData();
    form.append("video", videoFile);
    form.append("srt", srtFile);
    form.append("location_name", locationName);

    let response: Response;
    try {
      response = await fetch("/api/v1/missions/upload", {
        method: "POST",
        body: form,
      });
    } catch {
      throw new ApiProblemClientError({
        type: "https://aeroguard.local/problems/network-unreachable",
        title: "Gagal Mengunggah Video Drone",
        status: 503,
        detail: "Tidak dapat terhubung ke server lokal saat mengunggah rekaman drone.",
        instance: "/api/v1/missions/upload",
      });
    }
    if (!response.ok) {
      throw new ApiProblemClientError(await parseErrorProblem(response, "/api/v1/missions/upload"));
    }
    return (await response.json()) as SimulateIngestResponse;
  },

  deleteMission(missionId: string): Promise<{ status: string; mission_id: string }> {
    return requestJson<{ status: string; mission_id: string }>(
      `/api/v1/missions/${encodeURIComponent(missionId)}`,
      { method: "DELETE" }
    );
  },

  getMissionVideoUrl(missionId: string): string {
    return `/api/v1/missions/${encodeURIComponent(missionId)}/video`;
  },

  getMissionChanges(
    missionId: string,
    baselineMissionId?: string,
    signal?: AbortSignal
  ): Promise<MissionChangesResponse> {
    const query = baselineMissionId
      ? `?baseline_mission_id=${encodeURIComponent(baselineMissionId)}`
      : "";
    return requestJson<MissionChangesResponse>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/changes${query}`,
      { signal }
    );
  },

  submitPolygonReview(
    polyId: string,
    payload: {
      verdict: "confirmed" | "rejected";
      corrected_class?: string | null;
      operator_note?: string | null;
      is_hard_negative?: boolean;
      related_poly_ids?: string[];
    }
  ): Promise<{
    review_id: string;
    poly_id: string;
    verdict: "confirmed" | "rejected";
    hazard_class: string;
    is_hard_negative: boolean;
    reviewed_at: string;
  }> {
    return requestJson(`/api/v1/polygons/${encodeURIComponent(polyId)}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getSitrepPdfUrl(missionId: string): string {
    return `/api/v1/missions/${encodeURIComponent(missionId)}/report.pdf`;
  },

  getActiveLearningZipUrl(missionId: string): string {
    return `/api/v1/missions/${encodeURIComponent(missionId)}/active-learning.zip`;
  },

  async downloadBinaryFile(url: string, fallbackFilename: string): Promise<void> {
    let response: Response;
    try {
      response = await fetch(url);
    } catch {
      throw new ApiProblemClientError({
        type: "https://aeroguard.local/problems/network-unreachable",
        title: "Gagal Mengunduh Berkas",
        status: 503,
        detail: "Tidak dapat terhubung ke server lokal saat mengunduh berkas.",
        instance: url,
      });
    }
    if (!response.ok) {
      throw new ApiProblemClientError(await parseErrorProblem(response, url));
    }

    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") ?? "";
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] ?? fallbackFilename;

    const blobUrl = URL.createObjectURL(blob);
    try {
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
    } finally {
      URL.revokeObjectURL(blobUrl);
    }
  },
};
