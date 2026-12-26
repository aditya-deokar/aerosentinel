"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  MessageSquareText,
  Radar,
  Search,
} from "lucide-react";
import { toast } from "sonner";
import { ActivityLog } from "@/components/ActivityLog";
import { AlertsPanel } from "@/components/AlertsPanel";
import { AnalyticsCharts } from "@/components/AnalyticsCharts";
import { AskSentinelChat } from "@/components/AskSentinelChat";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { FrameExplorer } from "@/components/FrameExplorer";
import { LiveReplayBar } from "@/components/LiveReplayBar";
import { PropertyMap } from "@/components/PropertyMap";
import { TelemetryStrip } from "@/components/TelemetryStrip";
import { TopBar } from "@/components/TopBar";
import { api } from "@/lib/api";
import type {
  AlertRecord,
  AnalyticsData,
  EntityRecord,
  ExperimentsResponse,
  IndexedFrame,
  InjectKind,
  ReplayState,
  SessionInfo,
  SessionSummary,
  ZoneDef,
} from "@/lib/types";
import { useLiveSocket, type LiveEventMessage } from "@/lib/ws";

type TabId = "command" | "log" | "explorer" | "analytics" | "chat";

const TABS: { id: TabId; label: string; icon: typeof Radar }[] = [
  { id: "command", label: "Command Center", icon: Radar },
  { id: "log", label: "Activity Log", icon: Activity },
  { id: "explorer", label: "Frame Explorer", icon: Search },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "chat", label: "Ask Sentinel", icon: MessageSquareText },
];

const SEVERITY_RANK = { LOW: 1, MEDIUM: 2, HIGH: 3, CRITICAL: 4 } as const;

function sortAlerts(list: AlertRecord[]): AlertRecord[] {
  return [...list].sort((a, b) => {
    const rankDiff = (SEVERITY_RANK[b.severity] || 0) - (SEVERITY_RANK[a.severity] || 0);
    if (rankDiff !== 0) return rankDiff;
    return b.timestamp.localeCompare(a.timestamp);
  });
}

export default function HomePage() {
  const sessionReqIdRef = useRef(0);
  const [zones, setZones] = useState<ZoneDef[]>([]);
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>("demo-24h");
  const [activeTab, setActiveTab] = useState<TabId>("command");

  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [frames, setFrames] = useState<IndexedFrame[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [entities, setEntities] = useState<EntityRecord[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [experiments, setExperiments] = useState<ExperimentsResponse | null>(null);
  const [replayState, setReplayState] = useState<ReplayState>({
    session_id: "demo-24h",
    status: "completed",
    index: 0,
    total: 0,
    speed: 2,
  });

  const [loading, setLoading] = useState(true);
  const [wakingMsg, setWakingMsg] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refreshingSummary, setRefreshingSummary] = useState(false);
  const [explorerZone, setExplorerZone] = useState("");

  // Shared Evidence Drawer state
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedAlert, setSelectedAlert] = useState<AlertRecord | null>(null);
  const [selectedFrame, setSelectedFrame] = useState<IndexedFrame | null>(null);

  const loadSessionData = useCallback(async (sid: string) => {
    const reqId = ++sessionReqIdRef.current;
    const [sumRes, frameRes, alertRes, entRes, anaRes, expRes] = await Promise.all([
      api.getSummary(sid),
      api.searchFrames(sid, { top_k: 200 }),
      api.getAlerts(sid),
      api.getEntities(sid),
      api.getAnalytics(sid),
      api.getExperiments(sid),
    ]);
    // Ignore stale responses if the operator switched sessions mid-flight
    if (reqId !== sessionReqIdRef.current) return;
    setSummary(sumRes);
    setFrames(frameRes.results.map((r) => r.frame));
    setAlerts(sortAlerts(alertRes.alerts));
    setEntities(entRes.entities);
    setAnalytics(anaRes);
    setExperiments(expRes);
  }, []);

  // Initial bootstrap with gentle "Waking backend..." notice for sleeping free hosts
  useEffect(() => {
    let alive = true;
    const wakeTimer = setTimeout(() => {
      if (alive) setWakingMsg(true);
    }, 2000);

    (async () => {
      try {
        const [zRes, sRes] = await Promise.all([api.getZones(), api.getSessions()]);
        if (!alive) return;
        setZones(zRes.zones);
        setSessions(sRes.sessions);
        const preferred =
          sRes.sessions.find((s) => s.id === "demo-24h") || sRes.sessions[0];
        if (preferred) {
          setActiveSessionId(preferred.id);
          setReplayState(preferred.replay_state);
          await loadSessionData(preferred.id);
        }
      } catch (err) {
        if (alive) {
          toast.error(
            `Could not connect to backend: ${
              err instanceof Error ? err.message : "unknown error"
            }`
          );
        }
      } finally {
        clearTimeout(wakeTimer);
        if (alive) {
          setLoading(false);
          setWakingMsg(false);
        }
      }
    })();

    return () => {
      alive = false;
      clearTimeout(wakeTimer);
    };
  }, [loadSessionData]);

  const handleSelectSession = async (sid: string) => {
    setActiveSessionId(sid);
    setExplorerZone("");
    setDrawerOpen(false);
    const meta = sessions.find((s) => s.id === sid);
    if (meta) setReplayState(meta.replay_state);
    try {
      await loadSessionData(sid);
    } catch {
      toast.error("Failed to switch session.");
    }
  };

  // Real-time WebSocket event wiring
  const handleLiveMessage = useCallback(
    (msg: LiveEventMessage) => {
      const data = msg.data || {};
      if (msg.event === "frame_processed" && data.session_id === activeSessionId) {
        const incoming = data.frame as IndexedFrame;
        setFrames((prev) => {
          const exists = prev.some((f) => f.id === incoming.id);
          return exists
            ? prev.map((f) => (f.id === incoming.id ? incoming : f))
            : [...prev, incoming];
        });
      } else if (
        (msg.event === "alert_created" || msg.event === "alert_updated") &&
        data.session_id === activeSessionId
      ) {
        const incoming = data as unknown as AlertRecord;
        setAlerts((prev) => {
          const exists = prev.some((a) => a.alert_id === incoming.alert_id);
          const next = exists
            ? prev.map((a) => (a.alert_id === incoming.alert_id ? incoming : a))
            : [...prev, incoming];
          return sortAlerts(next);
        });
        setSelectedAlert((curr) =>
          curr?.alert_id === incoming.alert_id ? incoming : curr
        );
        if (msg.event === "alert_created") {
          if (incoming.severity === "CRITICAL") {
            toast.error(`${incoming.severity}: ${incoming.title}`);
          } else if (incoming.severity === "HIGH") {
            toast.warning(`${incoming.severity}: ${incoming.title}`);
          } else {
            toast.info(`${incoming.severity}: ${incoming.title}`);
          }
        }
      } else if (msg.event === "replay_state" && data.session_id === activeSessionId) {
        const st = data as unknown as ReplayState;
        setReplayState(st);
        if (st.status === "completed") {
          loadSessionData(activeSessionId).catch(() => {});
        } else if (st.status === "paused" && st.index === 0) {
          setFrames([]);
          setAlerts([]);
          setEntities([]);
          setAnalytics(null);
          setSummary(null);
          setDrawerOpen(false);
        }
      }
    },
    [activeSessionId, loadSessionData]
  );

  const { connected: wsConnected } = useLiveSocket(handleLiveMessage);

  const handleRefreshSummary = async () => {
    setRefreshingSummary(true);
    try {
      const s = await api.getSummary(activeSessionId, true);
      setSummary(s);
      toast.success("Summary updated");
    } catch {
      toast.error("Failed to refresh summary");
    } finally {
      setRefreshingSummary(false);
    }
  };

  const handleReplay = async (
    action: "start" | "pause" | "step" | "reset",
    speed: number
  ) => {
    setBusy(true);
    try {
      const res = await api.controlReplay(activeSessionId, action, speed);
      setReplayState(res.replay_state);
      if (action === "reset") {
        setFrames([]);
        setAlerts([]);
        setEntities([]);
        setAnalytics(null);
        setSummary(null);
        setDrawerOpen(false);
      } else if (action === "step") {
        await loadSessionData(activeSessionId);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setBusy(false);
    }
  };

  const handleInject = async (kind: InjectKind) => {
    setBusy(true);
    try {
      const res = await api.inject(activeSessionId, kind);
      setSummary(res.summary);
      await loadSessionData(activeSessionId);
      if (res.alerts.length > 0) {
        setSelectedAlert(res.alerts[0]);
        setSelectedFrame(null);
        setDrawerOpen(true);
      }
      toast.success(`Injected "${kind.replaceAll("_", " ")}" live`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Injection failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAckAlert = async (alertId: string, ack: boolean) => {
    try {
      const res = await api.ackAlert(alertId, ack);
      setAlerts((prev) =>
        prev.map((a) => (a.alert_id === alertId ? res.alert : a))
      );
      if (selectedAlert?.alert_id === alertId) {
        setSelectedAlert(res.alert);
      }
    } catch {
      toast.error("Failed to update alert");
    }
  };

  const openAlertDrawer = (alert: AlertRecord) => {
    setSelectedAlert(alert);
    const firstEvidence =
      frames.find((f) => alert.evidence_frame_ids.includes(f.frame_id)) || null;
    setSelectedFrame(firstEvidence);
    setDrawerOpen(true);
  };

  const openFrameDrawer = (frame: IndexedFrame) => {
    setSelectedFrame(frame);
    const linked =
      alerts.find(
        (a) =>
          frame.alert_ids.includes(a.alert_id) ||
          a.evidence_frame_ids.includes(frame.frame_id)
      ) || null;
    setSelectedAlert(linked);
    setDrawerOpen(true);
  };

  const openFrameById = async (frameId: string, preserveAlert = false) => {
    const local = frames.find((f) => f.frame_id === frameId);
    if (local) {
      if (preserveAlert) {
        setSelectedFrame(local);
        setDrawerOpen(true);
      } else {
        openFrameDrawer(local);
      }
      return;
    }
    try {
      const detail = await api.getFrameDetail(activeSessionId, frameId);
      setSelectedFrame(detail.frame);
      if (!preserveAlert) {
        setSelectedAlert(detail.alerts[0] || null);
      }
      setDrawerOpen(true);
    } catch {
      toast.error(`Frame ${frameId} not found`);
    }
  };

  const latestFrame = frames.length > 0 ? frames[frames.length - 1] : null;
  const activeSessionMode =
    sessions.find((s) => s.id === activeSessionId)?.mode ?? "simulated";
  // Derive drawer alert from live alerts array so merged frames/acks stay in sync
  const liveSelectedAlert = selectedAlert
    ? alerts.find((a) => a.alert_id === selectedAlert.alert_id) || selectedAlert
    : null;
  const criticalCount = alerts.filter(
    (a) => a.severity === "CRITICAL" && !a.acknowledged
  ).length;

  return (
    <div className="min-h-screen bg-[#070b14]">
      <TopBar
        sessions={sessions}
        activeSessionId={activeSessionId}
        onSelectSession={handleSelectSession}
        summary={summary}
        onRefreshSummary={handleRefreshSummary}
        refreshingSummary={refreshingSummary}
        wsConnected={wsConnected}
        criticalCount={criticalCount}
      />

      <main className="mx-auto max-w-[1440px] px-4 py-4 sm:px-6">
        {/* Navigation Tabs */}
        <nav className="mb-4 flex flex-wrap gap-1.5 border-b border-slate-800/80 pb-3">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                  active
                    ? "bg-cyan-500/15 text-cyan-200 ring-1 ring-cyan-500/35"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{t.label}</span>
              </button>
            );
          })}
        </nav>

        {loading ? (
          <div className="flex flex-col items-center justify-center rounded-xl border border-slate-800 bg-[#0b1222] py-24 text-center">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-500/30 border-t-cyan-400" />
            <p className="mt-4 text-sm font-medium text-slate-200">
              {wakingMsg
                ? "Waking AeroSentinel backend (free-tier cold start)..."
                : "Loading drone patrol intelligence..."}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Pre-seeding indexed frames, entities, and security alerts
            </p>
          </div>
        ) : (
          <>
            {activeTab === "command" && (
              <div className="space-y-4">
                <LiveReplayBar
                  replayState={replayState}
                  frameCount={frames.length}
                  onReplay={handleReplay}
                  onInject={handleInject}
                  busy={busy}
                />

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-stretch">
                  <div className="lg:col-span-7">
                    <PropertyMap
                      zones={zones}
                      frames={frames}
                      alerts={alerts}
                      activeFrame={latestFrame}
                      onSelectAlert={openAlertDrawer}
                      onSelectZone={(zid) => {
                        setExplorerZone(zid);
                        setActiveTab("explorer");
                      }}
                    />
                  </div>
                  <div className="lg:col-span-5">
                    <AlertsPanel
                      alerts={alerts}
                      onSelectAlert={openAlertDrawer}
                      onAckAlert={handleAckAlert}
                    />
                  </div>
                </div>

                <TelemetryStrip frame={latestFrame} />
              </div>
            )}

            {activeTab === "log" && (
              <ActivityLog
                frames={frames}
                entities={entities}
                zones={zones}
                onSelectFrame={openFrameDrawer}
              />
            )}

            {activeTab === "explorer" && (
              <FrameExplorer
                sessionId={activeSessionId}
                sessionMode={activeSessionMode}
                zones={zones}
                initialZone={explorerZone}
                onSelectFrame={openFrameDrawer}
              />
            )}

            {activeTab === "analytics" && (
              <AnalyticsCharts analytics={analytics} experiments={experiments} />
            )}

            {activeTab === "chat" && (
              <AskSentinelChat
                sessionId={activeSessionId}
                sessionMode={activeSessionMode}
                onSelectFrameId={openFrameById}
              />
            )}
          </>
        )}
      </main>

      <EvidenceDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        alert={liveSelectedAlert}
        frame={selectedFrame}
        allFrames={frames}
        entities={entities}
        onSelectFrameId={(fid) => openFrameById(fid, Boolean(liveSelectedAlert))}
        onAckAlert={handleAckAlert}
      />
    </div>
  );
}
