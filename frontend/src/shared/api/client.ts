import type {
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
  } catch {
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
    let problem: ProblemDetail;
    try {
      const parsed = (await response.json()) as Partial<ProblemDetail>;
      problem = {
        type: parsed.type ?? "about:blank",
        title: parsed.title ?? `HTTP ${response.status}`,
        status: parsed.status ?? response.status,
        detail: parsed.detail ?? "Permintaan tidak dapat diproses oleh server lokal.",
        instance: parsed.instance ?? url,
      };
    } catch {
      problem = {
        type: "about:blank",
        title: `HTTP ${response.status}`,
        status: response.status,
        detail: "Respons error tidak dapat dibaca dari server lokal.",
        instance: url,
      };
    }
    throw new ApiProblemClientError(problem);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getSystemHealth(): Promise<SystemHealth> {
    return requestJson<SystemHealth>("/api/v1/system/health");
  },

  listMissions(limit = 50): Promise<MissionListResponse> {
    return requestJson<MissionListResponse>(`/api/v1/missions?limit=${limit}`);
  },

  getMissionGeoJson(missionId: string): Promise<GeoJsonFeatureCollection> {
    return requestJson<GeoJsonFeatureCollection>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/geojson`
    );
  },

  getMissionKeyframes(missionId: string): Promise<KeyframeListResponse> {
    return requestJson<KeyframeListResponse>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/keyframes`
    );
  },

  simulateIngest(locationName: string, durationSec = 4): Promise<SimulateIngestResponse> {
    return requestJson<SimulateIngestResponse>("/api/v1/missions/simulate-ingest", {
      method: "POST",
      body: JSON.stringify({
        location_name: locationName,
        duration_sec: durationSec,
        fps: 5,
      }),
    });
  },

  getMissionChanges(
    missionId: string,
    baselineMissionId?: string
  ): Promise<MissionChangesResponse> {
    const query = baselineMissionId
      ? `?baseline_mission_id=${encodeURIComponent(baselineMissionId)}`
      : "";
    return requestJson<MissionChangesResponse>(
      `/api/v1/missions/${encodeURIComponent(missionId)}/changes${query}`
    );
  },

  submitPolygonReview(
    polyId: string,
    payload: {
      verdict: "confirmed" | "rejected";
      corrected_class?: string | null;
      operator_note?: string | null;
      is_hard_negative?: boolean;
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
};
