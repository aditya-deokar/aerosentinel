"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronUp, RefreshCw } from "lucide-react";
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
  EventRecord,
  ExperimentsResponse,
  IndexedFrame,
  InjectKind,
  PoliciesResponse,
  ReplayState,
  SessionInfo,
  SessionSummary,
  ZoneDef,
} from "@/lib/types";
import { useLiveSocket, type LiveEventMessage } from "@/lib/ws";

type TabId = "command" | "log" | "explorer" | "analytics" | "chat";

const TABS: { id: TabId; label: string }[] = [
  { id: "command", label: "Command Center" },
  { id: "log", label: "Activity Log" },
  { id: "explorer", label: "Frame Explorer" },
  { id: "analytics", label: "Analytics" },
  { id: "chat", label: "Ask Sentinel" },
];

const SEVERITY_RANK = { LOW: 1, MEDIUM: 2, HIGH: 3, CRITICAL: 4 } as const;

function sortAlerts(list: AlertRecord[]): AlertRecord[] {
  return [...list].sort((a, b) => {
    const rankDiff =
      (SEVERITY_RANK[b.severity] || 0) - (SEVERITY_RANK[a.severity] || 0);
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
  const [briefExpanded, setBriefExpanded] = useState(false);
  const [frames, setFrames] = useState<IndexedFrame[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [entities, setEntities] = useState<EntityRecord[]>([]);
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [policies, setPolicies] = useState<PoliciesResponse | null>(null);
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
    const [sumRes, frameRes, alertRes, entRes, evtRes, anaRes, expRes] =
      await Promise.all([
        api.getSummary(sid),
        api.searchFrames(sid, { top_k: 200 }),
        api.getAlerts(sid),
        api.getEntities(sid),
        api.getEvents(sid),
        api.getAnalytics(sid),
        api.getExperiments(sid),
      ]);
    if (reqId !== sessionReqIdRef.current) return;
    setSummary(sumRes);
    setFrames(frameRes.results.map((r) => r.frame));
    setAlerts(sortAlerts(alertRes.alerts));
    setEntities(entRes.entities);
    setEvents(evtRes.events);
    setAnalytics(anaRes);
    setExperiments(expRes);
  }, []);

  useEffect(() => {
    let alive = true;
    const wakeTimer = setTimeout(() => {
      if (alive) setWakingMsg(true);
    }, 2000);

    (async () => {
      try {
        const [zRes, sRes, pRes] = await Promise.all([
          api.getZones(),
          api.getSessions(),
          api.getPolicies(),
        ]);
        if (!alive) return;
        setZones(zRes.zones);
        setSessions(sRes.sessions);
        setPolicies(pRes);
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
    setBriefExpanded(false);
    const meta = sessions.find((s) => s.id === sid);
    if (meta) setReplayState(meta.replay_state);
    try {
      await loadSessionData(sid);
    } catch {
      toast.error("Failed to switch session.");
    }
  };

  const handleLiveMessage = useCallback(
    (msg: LiveEventMessage) => {
      const data = msg.data || {};
      if (
        msg.event === "frame_processed" &&
        data.session_id === activeSessionId
      ) {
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
      } else if (
        msg.event === "replay_state" &&
        data.session_id === activeSessionId
      ) {
        const st = data as unknown as ReplayState;
        setReplayState(st);
        if (st.status === "completed") {
          loadSessionData(activeSessionId).catch(() => {});
        } else if (st.status === "paused" && st.index === 0) {
          setFrames([]);
          setAlerts([]);
          setEntities([]);
          setEvents([]);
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
        setEvents([]);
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
  const liveSelectedAlert = selectedAlert
    ? alerts.find((a) => a.alert_id === selectedAlert.alert_id) || selectedAlert
    : null;
  const criticalCount = alerts.filter(
    (a) => a.severity === "CRITICAL" && !a.acknowledged
  ).length;

  return (
    <div className="min-h-screen bg-[#09090b]">
      <TopBar
        sessions={sessions}
        activeSessionId={activeSessionId}
        onSelectSession={handleSelectSession}
        wsConnected={wsConnected}
        criticalCount={criticalCount}
      />

      {/* Underline Tab Navigation */}
      <div className="border-b border-white/[0.07] bg-[#09090b]">
        <nav
          aria-label="Primary sections"
          className="mx-auto flex max-w-[1440px] gap-1 overflow-x-auto px-4 sm:px-6"
        >
          {TABS.map((t) => {
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`relative shrink-0 px-3 py-2.5 text-xs font-medium transition-colors duration-150 ${
                  active
                    ? "text-zinc-50"
                    : "text-zinc-500 hover:text-zinc-200"
                }`}
              >
                {t.label}
                {active && (
                  <span
                    aria-hidden="true"
                    className="absolute inset-x-1 bottom-0 h-[2px] bg-zinc-100"
                  />
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <main className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6">
        {loading ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-white/[0.08] bg-[#111216] py-24 text-center">
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-white/15 border-t-zinc-100" />
            <p className="mt-4 text-sm font-medium text-zinc-200">
              {wakingMsg
                ? "Waking AeroSentinel backend…"
                : "Loading patrol session…"}
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              Hydrating indexed frames, entity memory, and alerts
            </p>
          </div>
        ) : (
          <>
            {/* Calm Editorial Patrol Brief (disclosure) */}
            {summary && activeTab === "command" && (
              <section className="mb-4 rounded-lg border border-white/[0.08] bg-[#111216] px-4 py-3">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
                  <div className="min-w-0 flex-1">
                    <span className="text-[0.625rem] font-medium uppercase tracking-[0.1em] text-zinc-500">
                      Patrol Brief
                    </span>
                    <p className="mt-0.5 max-w-[92ch] text-[0.875rem] leading-relaxed text-zinc-100">
                      {summary.one_sentence_summary}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center justify-end gap-1 pt-0.5">
                    <button
                      onClick={handleRefreshSummary}
                      disabled={refreshingSummary}
                      title="Regenerate summary"
                      aria-label="Regenerate patrol summary"
                      className="rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-white/[0.06] hover:text-zinc-100 disabled:opacity-40"
                    >
                      <RefreshCw
                        className={`h-3.5 w-3.5 ${
                          refreshingSummary ? "animate-spin" : ""
                        }`}
                      />
                    </button>
                    <button
                      onClick={() => setBriefExpanded((v) => !v)}
                      aria-expanded={briefExpanded}
                      className="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-zinc-400 transition-colors hover:bg-white/[0.06] hover:text-zinc-100"
                    >
                      <span>Briefing</span>
                      {briefExpanded ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                    </button>
                  </div>
                </div>

                {briefExpanded && summary.briefing_bullets.length > 0 && (
                  <ul className="mt-3 space-y-1.5 border-t border-white/[0.07] pt-3 pl-4 text-xs leading-relaxed text-zinc-300">
                    {summary.briefing_bullets.map((b, i) => (
                      <li key={i} className="list-disc marker:text-zinc-600">
                        {b}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )}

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
                      policies={policies}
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
                events={events}
                zones={zones}
                onSelectFrame={openFrameDrawer}
                onSelectFrameId={(fid) => openFrameById(fid, false)}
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
              <AnalyticsCharts
                sessionId={activeSessionId}
                analytics={analytics}
                experiments={experiments}
              />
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
