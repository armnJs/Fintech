"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bell,
  Clock,
  ShieldAlert,
  CheckCircle2,
  CreditCard,
  Receipt,
  FastForward,
  CopyCheck,
} from "lucide-react";
import { api } from "@/lib/api";
import type { CaseSummary, Nudge, Payment, SystemConfig, User } from "@/lib/types";

interface Props {
  user: User;
  cases: CaseSummary[];
  onRefreshAll: () => void;
}

export function SelfCurePaymentsView({ user, cases, onRefreshAll }: Props) {
  const [config, setConfig] = useState<SystemConfig | null>(null);
  const [nudges, setNudges] = useState<Nudge[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");
  const [nudgeChannel, setNudgeChannel] = useState<"WHATSAPP" | "SMS" | "EMAIL">("WHATSAPP");
  const [receipt, setReceipt] = useState<{
    receipt_no: string;
    gateway_txn_id: string;
    account_no: string;
    borrower_name: string;
    amount_paid: number;
    method: string;
    confirmed_at: string;
    issuer: string;
  } | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "warn" | "err"; msg: string } | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [cfg, nList, pList] = await Promise.all([
        api.getConfig(user),
        api.getNudges(user),
        api.getPayments(user),
      ]);
      setConfig(cfg);
      setNudges(nList);
      setPayments(pList);
    } catch {
      // handled gracefully
    }
  }, [user]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!selectedCaseId && cases.length > 0) {
      const selfCure = cases.find((c) => c.channel === "DIGITAL_SELF_CURE" && c.status !== "PAID");
      setSelectedCaseId((selfCure || cases[0]).id);
    }
  }, [cases, selectedCaseId]);

  const setSimulatedHour = async (hour: number) => {
    try {
      const updated = await api.updateConfig(user, { simulated_hour_override: hour });
      setConfig(updated);
      setFeedback({
        type: updated.currently_in_quiet_hours ? "warn" : "ok",
        msg:
          hour === -1
            ? `Clock restored to real IST (${updated.effective_hour_ist}:00).`
            : `Simulated IST clock set to ${updated.effective_hour_ist}:00 (${
                updated.currently_in_quiet_hours ? "QUIET HOURS ACTIVE" : "PERMITTED WINDOW"
              }).`,
      });
    } catch (e) {
      setFeedback({ type: "err", msg: e instanceof Error ? e.message : "Config update failed" });
    }
  };

  const updateEmiThreshold = async (threshold: number) => {
    try {
      const updated = await api.updateConfig(user, { default_emi_threshold: threshold });
      setConfig(updated);
      onRefreshAll();
      setFeedback({
        type: "ok",
        msg: `Default threshold updated to >= ${threshold} missed EMIs; active cases re-scored.`,
      });
    } catch (e) {
      setFeedback({ type: "err", msg: e instanceof Error ? e.message : "Threshold update failed" });
    }
  };

  const handleSendNudge = async () => {
    if (!selectedCaseId) return;
    try {
      const res = await api.sendNudge(user, selectedCaseId, nudgeChannel);
      await loadData();
      onRefreshAll();
      if (res.status === "BLOCKED") {
        setFeedback({ type: "warn", msg: `Compliance Block Recorded: ${res.blocked_reason}` });
      } else {
        setFeedback({ type: "ok", msg: `${res.channel} nudge SENT with secure payment link.` });
      }
    } catch (e) {
      setFeedback({ type: "err", msg: e instanceof Error ? e.message : "Failed to send nudge" });
    }
  };

  const handleConfirmWebhook = async (txnId: string) => {
    try {
      const res = await api.triggerWebhook(txnId, "CONFIRMED");
      await loadData();
      onRefreshAll();
      setFeedback({
        type: "ok",
        msg: `Gateway Confirmed ${txnId} -> Case PAID! Receipt ${res.receipt_no}. ${res.learning_summary || ""}`,
      });
    } catch (e) {
      setFeedback({ type: "err", msg: e instanceof Error ? e.message : "Webhook failed" });
    }
  };

  const handleOpenReceipt = async (paymentId: string) => {
    try {
      const r = await api.getReceipt(user, paymentId);
      setReceipt(r);
    } catch (e) {
      setFeedback({ type: "err", msg: e instanceof Error ? e.message : "Receipt unavailable" });
    }
  };

  const handleSimulateNextDay = async () => {
    try {
      const res = await api.simulateNextDay(user);
      await loadData();
      onRefreshAll();
      setFeedback({
        type: res.broken_ptp_count > 0 ? "warn" : "ok",
        msg: `Next-Day Sweep (${res.evaluated_through}): ${res.broken_ptp_count} overdue PTP(s) flagged BROKEN & auto-escalated.`,
      });
    } catch (e) {
      setFeedback({ type: "err", msg: e instanceof Error ? e.message : "Simulation failed" });
    }
  };

  return (
    <div className="space-y-5">
      {feedback && (
        <div
          className={`flex items-center justify-between rounded-xl border px-4 py-3 text-xs ${
            feedback.type === "ok"
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              : feedback.type === "warn"
              ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
              : "border-rose-500/40 bg-rose-500/10 text-rose-200"
          }`}
        >
          <span>{feedback.msg}</span>
          <button onClick={() => setFeedback(null)} className="ml-4 underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Compliance Guardrails + Clock Controls */}
      {config && (
        <div className="grid gap-4 rounded-2xl border border-stone-200 bg-white p-3.5 md:grid-cols-2">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
              <Clock className="h-4 w-4 text-sky-400" />
              Compliance Guardrails & Quiet Hours Simulator
            </div>
            <p className="mt-1 text-xs text-stone-600">
              Quiet Hours: <strong className="text-stone-800">{config.quiet_start_hour}:00–{config.quiet_end_hour}:00 IST</strong> ·
              Weekly Cap: <strong className="text-stone-800">{config.max_nudges_per_week} nudges/case</strong> ·
              Effective Clock: <strong className="text-amber-300">{config.effective_hour_ist}:00 IST</strong>{" "}
              ({config.currently_in_quiet_hours ? "QUIET HOURS BLOCKING" : "OPEN FOR OUTREACH"})
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                onClick={() => setSimulatedHour(22)}
                className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/25"
              >
                Simulate 22:00 IST (Quiet Hours)
              </button>
              <button
                onClick={() => setSimulatedHour(11)}
                className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-500/25"
              >
                Simulate 11:00 IST (Permitted)
              </button>
              <button
                onClick={() => setSimulatedHour(-1)}
                className="rounded-lg border border-stone-300 bg-stone-100 px-3 py-1.5 text-xs text-stone-800 hover:bg-slate-700"
              >
                Use Live IST
              </button>
            </div>
          </div>

          <div className="flex flex-col justify-between rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
            <div>
              <div className="text-xs font-semibold text-stone-900">Configurable Default Threshold & PTP Sweep</div>
              <p className="mt-1 text-xs text-stone-600">
                Borrowers crossing the missed-EMI threshold are auto-flagged as DEFAULT.
              </p>
            </div>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs">
                <span className="text-stone-600">Default EMI Threshold:</span>
                {[2, 3, 4].map((n) => (
                  <button
                    key={n}
                    onClick={() => updateEmiThreshold(n)}
                    className={`rounded px-2.5 py-1 font-semibold ${
                      config.default_emi_threshold === n
                        ? "bg-sky-500 text-slate-950"
                        : "bg-stone-100 text-stone-700 hover:bg-slate-700"
                    }`}
                  >
                    {n} EMIs
                  </button>
                ))}
              </div>
              <button
                onClick={handleSimulateNextDay}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                <FastForward className="h-3.5 w-3.5" />
                Simulate Next Day (+1d PTP Escalation)
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Two columns: Digital Nudge Dispatcher + Payment Gateway Webhook Simulator */}
      <div className="grid gap-3.5 lg:grid-cols-2">
        <div className="space-y-3 rounded-2xl border border-stone-200 bg-white p-3.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
            <Bell className="h-4 w-4 text-sky-400" /> Digital Self-Cure Nudge Dispatcher
          </div>
          <div className="grid gap-2 sm:grid-cols-3">
            <select
              value={selectedCaseId}
              onChange={(e) => setSelectedCaseId(e.target.value)}
              className="sm:col-span-2 rounded-lg border border-stone-300 bg-[#FAF8F5] px-3 py-2 text-xs text-stone-900"
            >
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.account_no} — {c.borrower_name} ({c.channel})
                </option>
              ))}
            </select>
            <select
              value={nudgeChannel}
              onChange={(e) => setNudgeChannel(e.target.value as typeof nudgeChannel)}
              className="rounded-lg border border-stone-300 bg-[#FAF8F5] px-3 py-2 text-xs text-stone-900"
            >
              <option value="WHATSAPP">WhatsApp</option>
              <option value="SMS">SMS</option>
              <option value="EMAIL">Email</option>
            </select>
          </div>
          <button
            onClick={handleSendNudge}
            className="w-full rounded-xl bg-sky-500 py-2.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            Dispatch Nudge with Secure Payment Link
          </button>

          <div className="max-h-72 space-y-2 overflow-y-auto pt-2">
            {nudges.map((n) => (
              <div key={n.id} className="rounded-xl border border-stone-200 bg-stone-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-stone-900">{n.channel}</span>
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-bold ${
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
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0" /> {n.blocked_reason}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-3 rounded-2xl border border-stone-200 bg-white p-3.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
            <CreditCard className="h-4 w-4 text-emerald-400" /> Payment Gateway & Idempotent Webhooks
          </div>
          <p className="text-xs text-stone-600">
            Accounts move to <code className="text-emerald-300">PAID</code> only after gateway webhook
            confirmation. Replaying a confirmed webhook is rejected (<code className="text-rose-300">409 Conflict</code>).
          </p>

          <div className="max-h-80 space-y-2.5 overflow-y-auto pt-1">
            {payments.map((p) => (
              <div key={p.id} className="rounded-xl border border-stone-200 bg-stone-50 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-mono font-semibold text-stone-900">
                      {p.gateway_txn_id} · ₹{p.amount.toLocaleString("en-IN")}
                    </div>
                    <div className="text-[11px] text-stone-600">
                      Method: {p.method} {p.receipt_no ? `· Receipt: ${p.receipt_no}` : ""}
                    </div>
                  </div>
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                      p.status === "CONFIRMED"
                        ? "bg-emerald-500/20 text-emerald-300"
                        : "bg-amber-500/20 text-amber-300"
                    }`}
                  >
                    {p.status}
                  </span>
                </div>

                <div className="mt-2.5 flex flex-wrap gap-2">
                  {p.status === "INITIATED" ? (
                    <button
                      onClick={() => handleConfirmWebhook(p.gateway_txn_id)}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-3 py-1.5 text-[11px] font-semibold text-slate-950 hover:bg-emerald-400"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Fire Gateway Webhook (CONFIRMED)
                    </button>
                  ) : (
                    <>
                      <button
                        onClick={() => handleConfirmWebhook(p.gateway_txn_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-[11px] text-rose-300 hover:bg-rose-500/20"
                      >
                        <CopyCheck className="h-3.5 w-3.5" /> Replay Duplicate Webhook
                      </button>
                      <button
                        onClick={() => handleOpenReceipt(p.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-stone-300 bg-stone-100 px-2.5 py-1 text-[11px] text-stone-900 hover:bg-slate-700"
                      >
                        <Receipt className="h-3.5 w-3.5" /> View Digital Receipt
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Digital Receipt Modal */}
      {receipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-2xl border border-emerald-500/40 bg-white p-4 shadow-2xl">
            <div className="flex items-center gap-2 text-emerald-400">
              <Receipt className="h-5 w-5" />
              <h3 className="text-base font-bold text-stone-900">Official Digital Payment Receipt</h3>
            </div>
            <div className="mt-4 space-y-2 rounded-xl border border-stone-200 bg-[#FAF8F5] p-4 text-xs">
              <div className="flex justify-between">
                <span className="text-stone-600">Receipt No</span>
                <span className="font-mono text-emerald-300">{receipt.receipt_no}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-stone-600">Gateway Txn</span>
                <span className="font-mono text-stone-900">{receipt.gateway_txn_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-stone-600">Account</span>
                <span className="text-stone-900">{receipt.account_no}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-stone-600">Borrower</span>
                <span className="text-stone-900">{receipt.borrower_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-stone-600">Amount Paid</span>
                <span className="font-bold text-emerald-300">
                  ₹{receipt.amount_paid.toLocaleString("en-IN")}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-stone-600">Confirmed At</span>
                <span className="text-stone-700">{new Date(receipt.confirmed_at).toLocaleString()}</span>
              </div>
            </div>
            <button
              onClick={() => setReceipt(null)}
              className="mt-4 w-full rounded-xl bg-stone-100 py-2 text-xs font-semibold text-stone-900 hover:bg-slate-700"
            >
              Close Receipt
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
