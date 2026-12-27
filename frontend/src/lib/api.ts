import type {
  AlertRecord,
  AnalyticsData,
  EntityRecord,
  EventRecord,
  ExperimentsResponse,
  FrameDetailResponse,
  InjectKind,
  PoliciesResponse,
  QAResponse,
  ReplayState,
  SearchHit,
  SearchMode,
  SessionInfo,
  SessionSummary,
  ZoneDef,
} from "./types";

const RAW_API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const API_BASE = RAW_API_URL.replace(/\/+$/, "");

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${body || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getZones: () => fetchJson<{ zones: ZoneDef[] }>("/api/zones"),
  getPolicies: () => fetchJson<PoliciesResponse>("/api/policies"),
  getSessions: () => fetchJson<{ sessions: SessionInfo[] }>("/api/sessions"),
  getSummary: (sessionId: string, refresh = false) =>
    fetchJson<SessionSummary>(
      `/api/sessions/${encodeURIComponent(sessionId)}/summary${refresh ? "?refresh=true" : ""}`
    ),
  searchFrames: (
    sessionId: string,
    params: {
      q?: string;
      zone?: string;
      object_type?: string;
      alerts_only?: boolean;
      mode?: SearchMode;
      top_k?: number;
    } = {}
  ) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.zone) qs.set("zone", params.zone);
    if (params.object_type) qs.set("object_type", params.object_type);
    if (params.alerts_only) qs.set("alerts_only", "true");
    if (params.mode) qs.set("mode", params.mode);
    if (params.top_k) qs.set("top_k", String(params.top_k));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return fetchJson<{
      count: number;
      mode: SearchMode;
      results: SearchHit[];
    }>(`/api/sessions/${encodeURIComponent(sessionId)}/frames${suffix}`);
  },
  getFrameDetail: (sessionId: string, frameId: string) =>
    fetchJson<FrameDetailResponse>(
      `/api/sessions/${encodeURIComponent(sessionId)}/frames/${encodeURIComponent(frameId)}`
    ),
  getEntities: (sessionId: string) =>
    fetchJson<{ count: number; entities: EntityRecord[] }>(
      `/api/sessions/${encodeURIComponent(sessionId)}/entities`
    ),
  getEvents: (sessionId: string) =>
    fetchJson<{ count: number; events: EventRecord[] }>(
      `/api/sessions/${encodeURIComponent(sessionId)}/events`
    ),
  getAlerts: (sessionId: string, severity?: string) =>
    fetchJson<{
      count: number;
      unacknowledged_count: number;
      alerts: AlertRecord[];
    }>(
      `/api/sessions/${encodeURIComponent(sessionId)}/alerts${
        severity ? `?severity=${encodeURIComponent(severity)}` : ""
      }`
    ),
  ackAlert: (alertId: string, acknowledged?: boolean) =>
    fetchJson<{ alert: AlertRecord }>(`/api/alerts/${encodeURIComponent(alertId)}/ack`, {
      method: "POST",
      body: JSON.stringify({ acknowledged: acknowledged ?? null }),
    }),
  getAnalytics: (sessionId: string) =>
    fetchJson<AnalyticsData>(`/api/sessions/${encodeURIComponent(sessionId)}/analytics`),
  ask: (sessionId: string, question: string) =>
    fetchJson<QAResponse>(`/api/sessions/${encodeURIComponent(sessionId)}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  inject: (sessionId: string, kind: InjectKind) =>
    fetchJson<{
      kind: InjectKind;
      alerts: AlertRecord[];
      summary: SessionSummary;
    }>(`/api/sessions/${encodeURIComponent(sessionId)}/inject`, {
      method: "POST",
      body: JSON.stringify({ kind }),
    }),
  controlReplay: (
    sessionId: string,
    action: "start" | "pause" | "step" | "reset",
    speed = 2
  ) =>
    fetchJson<{ replay_state: ReplayState }>(
      `/api/sessions/${encodeURIComponent(sessionId)}/replay`,
      {
        method: "POST",
        body: JSON.stringify({ action, speed }),
      }
    ),
  getExperiments: (sessionId: string) =>
    fetchJson<ExperimentsResponse>(`/api/sessions/${encodeURIComponent(sessionId)}/experiments`),
};
