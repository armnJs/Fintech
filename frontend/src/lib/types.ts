export type UserRole = "AGENT" | "L1_MGR" | "L2_MGR" | "EXEC";

export interface User {
  id: string;
  username: string;
  name: string;
  role: UserRole;
  pincodes: string[];
  dpd_buckets: string[];
  region_city?: string;
  region_state?: string;
  performance_score: number;
  active: boolean;
}

export interface CaseSummary {
  id: string;
  portfolio_id: string;
  account_no: string;
  borrower_name: string;
  phone_masked: string;
  city: string;
  state: string;
  pincode: string;
  loan_type: string;
  dpd: number;
  dpd_bucket: string;
  missed_emis: number;
  emi_amount: number;
  overdue_amount: number;
  risk_score: number;
  risk_tier: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  risk_reasons: string[];
  next_best_action: string;
  is_default: boolean;
  channel: "FIELD_AGENT" | "DIGITAL_SELF_CURE";
  assigned_agent_id?: string | null;
  assigned_agent_name?: string | null;
  status: string;
  dispute_reason?: string | null;
  dispute_owner_id?: string | null;
  sentiment_label: "POSITIVE" | "NEUTRAL" | "NEGATIVE";
  sentiment_score: number;
  updated_at: string;
}

export interface FieldLog {
  id: string;
  client_event_uuid: string;
  case_id: string;
  agent_id: string;
  agent_name?: string | null;
  visit_type: string;
  gps_lat?: number | null;
  gps_lng?: number | null;
  checked_in_at: string;
  note_text?: string | null;
  note_language: string;
  sentiment_label?: string | null;
  sentiment_score?: number | null;
  synced_from_offline: boolean;
}

export interface PromiseToPay {
  id: string;
  client_event_uuid: string;
  case_id: string;
  agent_id?: string | null;
  promised_amount: number;
  promised_date: string;
  status: "PENDING" | "KEPT" | "BROKEN";
  escalated_to_id?: string | null;
  escalation_level: number;
  created_at: string;
}

export interface Payment {
  id: string;
  case_id: string;
  gateway_txn_id: string;
  amount: number;
  method: string;
  status: "INITIATED" | "CONFIRMED" | "FAILED";
  receipt_no?: string | null;
  confirmed_at?: string | null;
  created_at: string;
}

export interface Nudge {
  id: string;
  case_id: string;
  channel: "SMS" | "WHATSAPP" | "EMAIL";
  payment_link: string;
  message_body: string;
  status: "SENT" | "BLOCKED";
  sent_at?: string | null;
  blocked_reason?: string | null;
  created_at: string;
}

export interface AuditLog {
  id: string;
  case_id?: string | null;
  actor_id?: string | null;
  actor_role: string;
  action: string;
  old_state?: Record<string, unknown> | null;
  new_state?: Record<string, unknown> | null;
  timestamp: string;
}

export interface CaseDetail extends CaseSummary {
  field_logs: FieldLog[];
  promises: PromiseToPay[];
  payments: Payment[];
  nudges: Nudge[];
  audit_logs: AuditLog[];
}

export interface SystemConfig {
  default_emi_threshold: number;
  quiet_start_hour: number;
  quiet_end_hour: number;
  max_nudges_per_week: number;
  risk_weights: Record<string, number>;
  data_retention_days: number;
  simulated_hour_override: number | null;
  effective_hour_ist: number;
  currently_in_quiet_hours: boolean;
}

export interface OverviewMetrics {
  role: string;
  total_cases: number;
  paid_cases: number;
  default_cases: number;
  escalated_cases: number;
  disputed_cases: number;
  broken_ptps: number;
  field_channel_cases: number;
  digital_channel_cases: number;
  recovered_amount: number;
  outstanding_amount: number;
  collection_rate_pct: number;
  cost_per_recovery_inr: number;
  field_visit_count: number;
  nudges_sent_count: number;
  ageing_buckets: { bucket: string; cases: number; amount: number }[];
}

export interface SentimentCity {
  city: string;
  state: string;
  cases: number;
  positive: number;
  neutral: number;
  negative: number;
  avg_score: number;
  overall_mood: "POSITIVE" | "NEUTRAL" | "NEGATIVE";
  lat: number;
  lng: number;
}

export interface SentimentState {
  state: string;
  cases: number;
  positive: number;
  neutral: number;
  negative: number;
  avg_score: number;
  overall_mood: "POSITIVE" | "NEUTRAL" | "NEGATIVE";
}

export interface LeaderboardEntry {
  rank: number;
  agent_id: string;
  name: string;
  region_city?: string;
  assigned_cases: number;
  paid_cases: number;
  recovered_amount: number;
  field_checkins: number;
  ptps_kept: number;
  ptps_total: number;
  resolution_rate_pct: number;
  performance_score: number;
}

export interface FieldMapPoint {
  log_id: string;
  case_id: string;
  account_no: string;
  borrower_name: string;
  city: string;
  agent_name: string;
  visit_type: string;
  gps_lat: number;
  gps_lng: number;
  checked_in_at: string;
  note_text?: string;
  sentiment_label?: string;
  synced_from_offline: boolean;
}

export type Case = CaseSummary;

export interface LearningEvent {
  id: number | string;
  case_id?: string | null;
  trigger: string;
  factor: string;
  old_weight: number;
  new_weight: number;
  rationale: string;
  created_at: string;
}

export interface SyncPushItem {
  client_event_uuid: string;
  case_id: string;
  type: "CHECKIN" | "NOTE" | "PTP" | "DISPUTE";
  payload: Record<string, unknown>;
  created_at: string;
}

export interface SyncPushResult {
  client_event_uuid: string;
  status: "SYNCED" | "DUPLICATE" | "CONFLICT" | "ERROR";
  server_id?: string | null;
  error?: string | null;
}
