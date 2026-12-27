export type Severity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type SearchMode = "keyword" | "vector" | "hybrid";
export type InjectKind =
  | "midnight_intruder"
  | "repeat_truck"
  | "warehouse_breach"
  | "low_battery";

export interface ZoneDef {
  id: string;
  name: string;
  type: "normal" | "entry" | "restricted" | "dock";
  restricted: boolean;
  map_rect: { x: number; y: number; w: number; h: number };
  center_lat: number;
  center_lon: number;
  radius_m: number;
  polygon_norm: [number, number][];
}

export interface TelemetryPacket {
  timestamp: string;
  drone_id: string;
  lat: number;
  lon: number;
  altitude_m: number;
  speed_ms: number;
  heading_deg: number;
  battery_pct: number;
  flight_status: "standby" | "taking_off" | "in_flight" | "landing" | "returning_home";
  dock_status: "docked" | "launched" | "charging" | "error";
}

export interface DetectedObject {
  object_type: string;
  subtype?: string | null;
  color?: string | null;
  make_model?: string | null;
  count: number;
  confidence: number;
  attribute_confidence?: number | null;
  track_key?: string | null;
  bbox_norm?: [number, number, number, number] | null;
  foot_point_norm?: [number, number] | null;
  whitelisted: boolean;
}

export interface IndexedFrame {
  id: string;
  session_id: string;
  frame_id: string;
  timestamp: string;
  source: "sim_text" | "video_frame" | "injected";
  zone: string;
  activity: string;
  description: string;
  summary_line: string;
  image_url?: string | null;
  objects: DetectedObject[];
  telemetry?: TelemetryPacket | null;
  telemetry_stale: boolean;
  entity_ids: string[];
  alert_ids: string[];
  searchable_text: string;
}

export interface SearchHit {
  frame: IndexedFrame;
  score: number;
  match_reason: string;
  keyword_rank?: number | null;
  vector_rank?: number | null;
  vector_similarity?: number | null;
}

export interface EntityRecord {
  entity_id: string;
  session_id: string;
  canonical_label: string;
  display_name: string;
  object_type: string;
  visit_count: number;
  first_seen: string;
  last_seen: string;
  zones_visited: string[];
  frame_ids: string[];
  whitelisted: boolean;
  track_status?: "active" | "closed";
  is_temporary_id?: boolean;
}

export interface EventRecord {
  event_id: string;
  session_id: string;
  event_type: string;
  title: string;
  summary: string;
  zone: string;
  zones_visited: string[];
  entity_id?: string | null;
  track_status: "active" | "closed";
  started_at: string;
  ended_at: string;
  duration_sec: number;
  frame_ids: string[];
  severity_hint?: Severity | null;
  is_anomalous: boolean;
  pattern_note?: string | null;
  metadata?: Record<string, unknown>;
}

export interface DecisionTrace {
  perception?: {
    source?: string;
    frame_id?: string;
    object_count?: number;
    has_image_input?: boolean;
    summary_line?: string;
  };
  temporal?: {
    entity_id?: string | null;
    entity_key?: string;
    visit_count?: number | null;
    dwell_sec?: number;
    path_linearity?: number | null;
    event_id?: string | null;
    pattern_note?: string | null;
  };
  policy?: {
    rule_id?: string;
    severity?: string;
    after_hours?: boolean;
    in_restricted_zone?: boolean;
    thresholds?: Record<string, unknown>;
  };
  action?: {
    route?: string;
    llm_enriched?: boolean;
    dedup_merged?: boolean;
    frame_count?: number;
    escalated?: boolean;
  };
}

export interface PolicyItem {
  rule_id: string;
  name: string;
  severity: string;
  threshold: string;
}

export interface PoliciesResponse {
  policies: PolicyItem[];
  cooldown_seconds: number;
  after_hours_window: string;
}

export interface AlertRecord {
  alert_id: string;
  session_id: string;
  rule_id: string;
  alert_type: string;
  severity: Severity;
  zone: string;
  title: string;
  explanation: string;
  recommended_action: string;
  evidence_frame_ids: string[];
  entity_id?: string | null;
  event_id?: string | null;
  telemetry_snapshot?: Record<string, unknown> | null;
  decision_trace?: DecisionTrace | null;
  timestamp: string;
  acknowledged: boolean;
}

export interface ReplayState {
  session_id: string;
  status: "running" | "paused" | "completed" | "replaying";
  index: number;
  total: number;
  speed: number;
}

export interface SessionInfo {
  id: string;
  name: string;
  mode: "simulated" | "aerial_video";
  started_at?: string | null;
  ended_at?: string | null;
  summary_one_sentence?: string | null;
  briefing_bullets: string[];
  status: string;
  frame_count: number;
  alert_count: number;
  critical_alert_count: number;
  entity_count: number;
  event_count?: number;
  replay_state: ReplayState;
}

export interface SessionSummary {
  one_sentence_summary: string;
  briefing_bullets: string[];
  generated_by: string;
}

export interface AnalyticsData {
  session_id: string;
  events_by_hour: { hour: string; count: number }[];
  objects_by_type: { type: string; count: number }[];
  alerts_by_severity: { severity: Severity; count: number }[];
  telemetry_trend: {
    frame_id: string;
    time: string;
    altitude_m: number;
    battery_pct: number;
    speed_ms: number;
  }[];
}

export interface QAResponse {
  answer: string;
  cited_frame_ids: string[];
  tools_used: string[];
  evidence_preview: {
    frame_id: string;
    timestamp: string;
    zone: string;
    summary_line: string;
    image_url?: string | null;
  }[];
  generated_by: string;
}

export interface FrameDetailResponse {
  frame: IndexedFrame;
  entities: EntityRecord[];
  alerts: AlertRecord[];
}

export interface ExperimentsResponse {
  available: boolean;
  results: {
    generated_at: string;
    dataset: string;
    exp1_alerting: {
      baseline_type: string;
      strategies: {
        name: string;
        precision: number;
        recall: number;
        f1: number;
        fp: number;
        fn: number;
        avg_latency_ms: number;
        enrichment_llm_calls: number;
        call_reduction_vs_naive_pct?: number;
      }[];
    };
    exp2_retrieval: {
      modes: Record<
        SearchMode,
        {
          hit_at_1: number;
          hit_at_3: number;
          mrr: number;
          by_category_hit_at_3: Record<string, number>;
        }
      >;
    };
    exp3_compression: {
      raw_approx_tokens: number;
      digest_approx_tokens: number;
      token_reduction_pct: number;
      facts_preserved: number;
      facts_total: number;
    };
  } | null;
}
