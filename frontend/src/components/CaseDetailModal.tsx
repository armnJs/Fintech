"use client";

import { useEffect, useState } from "react";
import {
  X,
  MapPin,
  ShieldAlert,
  Clock,
  CheckCircle2,
  Receipt,
  MessageSquare,
  FileText,
  WifiOff,
} from "lucide-react";
import { api } from "@/lib/api";
import type { CaseDetail, User } from "@/lib/types";

interface Props {
  caseId: string | null;
  user: User;
  onClose: () => void;
}

export function CaseDetailModal({ caseId, user, onClose }: Props) {
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"logs" | "ptps" | "payments" | "nudges" | "audit">("logs");

  useEffect(() => {
    if (!caseId) return;
    setLoading(true);
    setError(null);
    api
      .getCaseDetail(user, caseId)
      .then(setDetail)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load case"))
      .finally(() => setLoading(false));
  }, [caseId, user]);

  if (!caseId) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-stone-300 bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-stone-200 px-6 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-sky-500/15 px-2 py-0.5 font-mono text-xs text-sky-300">
                {detail?.account_no || "Loading..."}
              </span>
              {detail?.is_default && (
                <span className="rounded bg-rose-500/20 px-2 py-0.5 text-xs font-semibold text-rose-300">
                  DEFAULT
                </span>
              )}
              {detail && (
                <span className="rounded bg-stone-100 px-2 py-0.5 text-xs text-stone-700">
                  {detail.status}
                </span>
              )}
              {detail && (
                <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-xs text-indigo-300">
                  {detail.channel}
                </span>
              )}
            </div>
            <h2 className="mt-1 text-lg font-semibold text-stone-900">
              {detail?.borrower_name || "Single Shared Case Record"}
            </h2>
            {detail && (
              <p className="text-xs text-stone-600">
                {detail.loan_type} · {detail.city}, {detail.state} ({detail.pincode}) · Phone ({user.role} mask):{" "}
                <span className="font-mono text-amber-300">{detail.phone_masked}</span>
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-stone-600 hover:bg-stone-100 hover:text-stone-900"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading && <p className="text-sm text-stone-600">Loading shared case trail...</p>}
          {error && <p className="rounded-lg bg-rose-500/15 p-3 text-sm text-rose-300">{error}</p>}

          {detail && (
            <>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
                  <div className="text-xs text-stone-600">Overdue / EMI</div>
                  <div className="mt-1 text-xl font-bold text-stone-900">
                    ₹{detail.overdue_amount.toLocaleString("en-IN")}
                  </div>
                  <div className="mt-1 text-xs text-stone-600">
                    EMI ₹{detail.emi_amount.toLocaleString("en-IN")} · {detail.dpd} DPD ({detail.dpd_bucket}) ·{" "}
                    {detail.missed_emis} missed EMIs
                  </div>
                </div>

                <div className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
                  <div className="flex items-center justify-between text-xs text-stone-600">
                    <span>Explainable Risk Score</span>
                    <span className="font-semibold text-amber-300">{detail.risk_tier}</span>
                  </div>
                  <div className="mt-1 text-xl font-bold text-stone-900">{detail.risk_score} / 100</div>
                  <ul className="mt-2 space-y-1 text-xs text-stone-700">
                    {detail.risk_reasons.map((r, i) => (
                      <li key={i}>• {r}</li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
                  <div className="text-xs text-stone-600">Next-Best Action & Mood</div>
                  <div className="mt-1 text-sm font-medium text-emerald-300">{detail.next_best_action}</div>
                  <div className="mt-2 flex items-center gap-2 text-xs">
                    <span className="text-stone-600">Sentiment:</span>
                    <span
                      className={`rounded px-2 py-0.5 font-semibold ${
                        detail.sentiment_label === "POSITIVE"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : detail.sentiment_label === "NEGATIVE"
                          ? "bg-rose-500/20 text-rose-300"
                          : "bg-amber-500/20 text-amber-300"
                      }`}
                    >
                      {detail.sentiment_label} ({detail.sentiment_score})
                    </span>
                  </div>
                  {detail.assigned_agent_name && (
                    <div className="mt-2 text-xs text-stone-600">Owner: {detail.assigned_agent_name}</div>
                  )}
                </div>
              </div>

              <div className="mt-5 flex flex-wrap gap-2 border-b border-stone-200 pb-3">
                {[
                  { id: "logs", label: `Field & Voice Logs (${detail.field_logs.length})` },
                  { id: "ptps", label: `Promises (${detail.promises.length})` },
                  { id: "payments", label: `Payments (${detail.payments.length})` },
                  { id: "nudges", label: `Nudges (${detail.nudges.length})` },
                  { id: "audit", label: `Audit Trail (${detail.audit_logs.length})` },
                ].map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setTab(t.id as typeof tab)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                      tab === t.id
                        ? "bg-sky-500 text-slate-950"
                        : "bg-stone-100 text-stone-700 hover:bg-slate-700"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <div className="mt-4 space-y-3">
                {tab === "logs" &&
                  (detail.field_logs.length === 0 ? (
                    <p className="text-xs text-stone-600">No field check-ins recorded yet.</p>
                  ) : (
                    detail.field_logs.map((l) => (
                      <div key={l.id} className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2 font-medium text-stone-900">
                            <MapPin className="h-3.5 w-3.5 text-emerald-400" />
                            <span>{l.visit_type}</span>
                            {l.synced_from_offline && (
                              <span className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">
                                <WifiOff className="h-3 w-3" /> Synced Offline
                              </span>
                            )}
                            {l.sentiment_label && (
                              <span className="rounded bg-stone-100 px-1.5 py-0.5 text-[10px] text-stone-700">
                                {l.sentiment_label} · {l.note_language}
                              </span>
                            )}
                          </div>
                          <span className="text-stone-600">
                            {new Date(l.checked_in_at).toLocaleString()}
                          </span>
                        </div>
                        {l.note_text && <p className="mt-1.5 text-stone-800">“{l.note_text}”</p>}
                        <div className="mt-1 text-[11px] text-stone-500">
                          GPS: {l.gps_lat?.toFixed(4) ?? "—"}, {l.gps_lng?.toFixed(4) ?? "—"} · UUID:{" "}
                          <span className="font-mono">{l.client_event_uuid.slice(0, 12)}…</span>
                        </div>
                      </div>
                    ))
                  ))}

                {tab === "ptps" &&
                  (detail.promises.length === 0 ? (
                    <p className="text-xs text-stone-600">No Promises-to-Pay logged.</p>
                  ) : (
                    detail.promises.map((p) => (
                      <div key={p.id} className="flex items-center justify-between rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3 text-xs">
                        <div>
                          <div className="font-semibold text-stone-900">
                            Promised ₹{p.promised_amount.toLocaleString("en-IN")} by {p.promised_date}
                          </div>
                          <div className="text-stone-600">
                            Escalation Level: {p.escalation_level}
                          </div>
                        </div>
                        <span
                          className={`rounded px-2 py-0.5 font-semibold ${
                            p.status === "KEPT"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : p.status === "BROKEN"
                              ? "bg-rose-500/20 text-rose-300"
                              : "bg-amber-500/20 text-amber-300"
                          }`}
                        >
                          {p.status}
                        </span>
                      </div>
                    ))
                  ))}

                {tab === "payments" &&
                  (detail.payments.length === 0 ? (
                    <p className="text-xs text-stone-600">No payments initiated or confirmed.</p>
                  ) : (
                    detail.payments.map((pay) => (
                      <div key={pay.id} className="flex items-center justify-between rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3 text-xs">
                        <div>
                          <div className="flex items-center gap-2 font-semibold text-stone-900">
                            <Receipt className="h-3.5 w-3.5 text-emerald-400" />
                            ₹{pay.amount.toLocaleString("en-IN")} via {pay.method}
                          </div>
                          <div className="mt-0.5 font-mono text-[11px] text-stone-600">
                            Txn: {pay.gateway_txn_id} {pay.receipt_no ? `· Receipt: ${pay.receipt_no}` : ""}
                          </div>
                        </div>
                        <span
                          className={`rounded px-2 py-0.5 font-semibold ${
                            pay.status === "CONFIRMED"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-amber-500/20 text-amber-300"
                          }`}
                        >
                          {pay.status}
                        </span>
                      </div>
                    ))
                  ))}

                {tab === "nudges" &&
                  (detail.nudges.length === 0 ? (
                    <p className="text-xs text-stone-600">No digital nudges dispatched yet.</p>
                  ) : (
                    detail.nudges.map((n) => (
                      <div key={n.id} className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="inline-flex items-center gap-1.5 font-semibold text-stone-900">
                            <MessageSquare className="h-3.5 w-3.5 text-sky-400" />
                            {n.channel}
                          </span>
                          <span
                            className={`rounded px-2 py-0.5 font-semibold ${
                              n.status === "SENT"
                                ? "bg-emerald-500/20 text-emerald-300"
                                : "bg-rose-500/20 text-rose-300"
                            }`}
                          >
                            {n.status}
                          </span>
                        </div>
                        <p className="mt-1 text-stone-700">{n.message_body}</p>
                        {n.blocked_reason && (
                          <p className="mt-1 flex items-center gap-1 text-rose-300">
                            <ShieldAlert className="h-3.5 w-3.5" /> {n.blocked_reason}
                          </p>
                        )}
                      </div>
                    ))
                  ))}

                {tab === "audit" &&
                  detail.audit_logs.map((a) => (
                    <div key={a.id} className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 font-mono font-semibold text-sky-300">
                          <FileText className="h-3.5 w-3.5" /> {a.action}
                        </span>
                        <span className="inline-flex items-center gap-1 text-stone-600">
                          <Clock className="h-3 w-3" /> {new Date(a.timestamp).toLocaleString()} ({a.actor_role})
                        </span>
                      </div>
                      {a.new_state && (
                        <pre className="mt-1.5 overflow-x-auto rounded bg-white p-2 text-[11px] text-stone-700">
                          {JSON.stringify(a.new_state, null, 2)}
                        </pre>
                      )}
                    </div>
                  ))}
              </div>
            </>
          )}
        </div>
        <div className="flex items-center justify-between border-t border-stone-200 bg-stone-50 px-6 py-3 text-xs text-stone-600">
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
            Single Shared Case Record · 7-Year Retention Policy
          </span>
          <button
            onClick={onClose}
            className="rounded-lg bg-stone-100 px-3 py-1.5 text-stone-900 hover:bg-slate-700"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
