import type { z } from "zod";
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
import {
  AuthStatusSchema,
  BasemapInfoSchema,
  GeoJsonFeatureCollectionSchema,
  MissionListResponseSchema,
  PolygonGeometryUpdateResponseSchema,
  SimulateIngestResponseSchema,
  SystemHealthSchema,
} from "./schemas";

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

async function requestJson<T>(
  url: string,
  init?: RequestInit,
  schema?: z.ZodType<unknown>
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      credentials: "same-origin",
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

  const json: unknown = await response.json();
  if (schema) {
    const parsed = schema.safeParse(json);
    if (!parsed.success) {
      throw new ApiProblemClientError({
        type: "https://aeroguard.local/problems/invalid-api-payload",
        title: "Skema Respons API Tidak Valid",
        status: 502,
        detail: `Respons dari ${url} tidak sesuai kontrak data (${parsed.error.issues[0]?.message ?? "invalid shape"}).`,
        instance: url,
      });
    }
    return parsed.data as T;
  }
  return json as T;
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

export interface AuthStatus {
  auth_required: boolean;
  authenticated: boolean;
}

export const apiClient = {
  getAuthStatus(signal?: AbortSignal): Promise<AuthStatus> {
    return requestJson<AuthStatus>("/api/v1/auth/status", { signal }, AuthStatusSchema);
  },

  loginOperator(pin: string): Promise<AuthStatus> {
    return requestJson<AuthStatus>(
      "/api/v1/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ pin }),
      },
      AuthStatusSchema
    );
  },

  logoutOperator(): Promise<AuthStatus> {
    return requestJson<AuthStatus>(
      "/api/v1/auth/logout",
      {
        method: "POST",
      },
      AuthStatusSchema
    );
  },

  getSystemHealth(signal?: AbortSignal): Promise<SystemHealth> {
    return requestJson<SystemHealth>("/api/v1/system/health", { signal }, SystemHealthSchema);
  },

  getSyncQueue(limit = 20, signal?: AbortSignal): Promise<SyncQueueListResponse> {
    return requestJson<SyncQueueListResponse>(`/api/v1/sync/queue?limit=${limit}`, { signal });
  },

  listMissions(limit = 50, signal?: AbortSignal): Promise<MissionListResponse> {
    return requestJson<MissionListResponse>(
      `/api/v1/missions?limit=${limit}`,
      { signal },
      MissionListResponseSchema
    );
  },

  getMissionGeoJson(missionId: string, signal?: AbortSignal): Promise<GeoJsonFeatureCollection> {
    return requestJson<GeoJsonFeatureCollection>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/geojson`,
      { signal },
      GeoJsonFeatureCollectionSchema
    );
  },

  getMissionKeyframes(missionId: string, signal?: AbortSignal): Promise<KeyframeListResponse> {
    return requestJson<KeyframeListResponse>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/keyframes`,
      { signal }
    );
  },

  getBasemapInfo(signal?: AbortSignal): Promise<BasemapInfo> {
    return requestJson<BasemapInfo>("/api/v1/gis/basemap-info", { signal }, BasemapInfoSchema);
  },

  getOfflineRoads(signal?: AbortSignal): Promise<GeoJSON.FeatureCollection> {
    return requestJson<GeoJSON.FeatureCollection>("/api/v1/gis/roads", {
      signal,
      cache: "no-cache",
    });
  },

  simulateIngest(
    locationName: string,
    durationSec = 4,
    scenario: "galodo_event" | "baseline" = "galodo_event"
  ): Promise<SimulateIngestResponse> {
    return requestJson<SimulateIngestResponse>(
      "/api/v1/missions/simulate-ingest",
      {
        method: "POST",
        body: JSON.stringify({
          location_name: locationName,
          duration_sec: durationSec,
          fps: 5,
          scenario,
        }),
      },
      SimulateIngestResponseSchema
    );
  },

  async uploadMission(
    videoFile: File,
    srtFile: File,
    locationName: string,
    onProgress?: (percent: number) => void
  ): Promise<SimulateIngestResponse> {
    const form = new FormData();
    form.append("video", videoFile);
    form.append("srt", srtFile);
    form.append("location_name", locationName);

    if (onProgress && typeof XMLHttpRequest !== "undefined") {
      return new Promise<SimulateIngestResponse>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", "/api/v1/missions/upload");
        xhr.withCredentials = true;
        xhr.timeout = 180_000;
        xhr.setRequestHeader("Accept", "application/json");
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable && ev.total > 0) {
            onProgress(Math.min(100, Math.round((ev.loaded / ev.total) * 100)));
          }
        };
        xhr.ontimeout = () => {
          reject(
            new ApiProblemClientError({
              type: "https://aeroguard.local/problems/upload-timeout",
              title: "Unggahan Melebihi Batas Waktu",
              status: 504,
              detail: "Pengunggahan video melebihi 3 menit. Periksa koneksi Wi-Fi Posko dan coba lagi.",
              instance: "/api/v1/missions/upload",
            })
          );
        };
        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            try {
              resolve(JSON.parse(xhr.responseText) as SimulateIngestResponse);
            } catch {
              reject(
                new ApiProblemClientError({
                  type: "about:blank",
                  title: "Respons Tidak Valid",
                  status: 500,
                  detail: "Server mengembalikan format respons yang tidak dapat dibaca.",
                  instance: "/api/v1/missions/upload",
                })
              );
            }
          } else {
            try {
              const parsed = JSON.parse(xhr.responseText) as Partial<ProblemDetail>;
              reject(
                new ApiProblemClientError({
                  type: parsed.type ?? "about:blank",
                  title: parsed.title ?? `HTTP ${xhr.status}`,
                  status: parsed.status ?? xhr.status,
                  detail: parsed.detail ?? "Gagal memproses video drone yang diunggah.",
                  instance: parsed.instance ?? "/api/v1/missions/upload",
                })
              );
            } catch {
              reject(
                new ApiProblemClientError({
                  type: "about:blank",
                  title: `HTTP ${xhr.status}`,
                  status: xhr.status,
                  detail: "Gagal memproses video drone yang diunggah.",
                  instance: "/api/v1/missions/upload",
                })
              );
            }
          }
        };
        xhr.onerror = () => {
          reject(
            new ApiProblemClientError({
              type: "https://aeroguard.local/problems/network-unreachable",
              title: "Gagal Mengunggah Video Drone",
              status: 503,
              detail: "Tidak dapat terhubung ke server lokal saat mengunggah rekaman drone.",
              instance: "/api/v1/missions/upload",
            })
          );
        };
        xhr.send(form);
      });
    }

    let response: Response;
    try {
      response = await fetch("/api/v1/missions/upload", {
        method: "POST",
        credentials: "same-origin",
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

  deleteAllSimulations(): Promise<{ deleted_count: number }> {
    return requestJson<{ deleted_count: number }>("/api/v1/missions/simulations", {
      method: "DELETE",
    });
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

  getMetricsCsvUrl(missionId: string): string {
    return `/api/v1/missions/${encodeURIComponent(missionId)}/metrics.csv`;
  },

  async updatePolygonGeometry(
    polyId: string,
    coordinates: number[][][],
    relatedPolyIds: string[] = []
  ): Promise<{
    poly_id: string;
    area_m2: number;
    centroid_lat: number;
    centroid_lon: number;
    intersects_road: boolean;
    road_name?: string | null;
  }> {
    return requestJson(
      `/api/v1/polygons/${encodeURIComponent(polyId)}/geometry`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ coordinates, related_poly_ids: relatedPolyIds }),
      },
      PolygonGeometryUpdateResponseSchema
    );
  },

  async downloadBinaryFile(url: string, fallbackFilename: string): Promise<void> {
    let response: Response;
    try {
      response = await fetch(url, { credentials: "same-origin" });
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
