"use client";

import { useCallback, useEffect, useState } from "react";
import {
  MapPin,
  Mic,
  MicOff,
  WifiOff,
  RefreshCw,
  CalendarClock,
  CreditCard,
  AlertTriangle,
  Eye,
  CheckCircle2,
  Send,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  cacheWorklistCases,
  enqueueOfflineEvent,
  getCachedWorklistCases,
  offlineDb,
  type QueuedOfflineEvent,
} from "@/lib/offlineDb";
import type { CaseSummary, User } from "@/lib/types";

interface Props {
  user: User;
  agents: User[];
  isOfflineSimulated: boolean;
  onToggleOfflineSim: () => void;
  onOpenCase: (caseId: string) => void;
  onDataChanged: () => void;
}

const CITY_DEFAULT_GPS: Record<string, [number, number]> = {
  Mumbai: [19.076, 72.8777],
  Pune: [18.5204, 73.8567],
  Bengaluru: [12.9716, 77.5946],
  Chennai: [13.0827, 80.2707],
  Delhi: [28.6139, 77.209],
  Hyderabad: [17.385, 78.4867],
  Jaipur: [26.9124, 75.7873],
  Ahmedabad: [23.0225, 72.5714],
};

const VOICE_PRESETS = [
  { lang: "hi", label: "Hindi: कल पगार आने पर भर दूंगा", text: "कल पगार आने पर भर दूंगा" },
  { lang: "mr", label: "Marathi: उद्या पैसे देणार आहे", text: "उद्या पैसे देणार आहे" },
  { lang: "ta", label: "Tamil: வேலை இல்லை, பணம் இல்லை", text: "வேலை இல்லை, பணம் இல்லை" },
  { lang: "en", label: "English: Lost job, hospital emergency", text: "Lost job last month, hospital emergency" },
];

export function AgentPwaView({
  user,
  agents,
  isOfflineSimulated,
  onToggleOfflineSim,
  onOpenCase,
  onDataChanged,
}: Props) {
  const [selectedAgentId, setSelectedAgentId] = useState(
    user.role === "AGENT" ? user.id : agents[0]?.id || "usr-agent-1"
  );
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [activeCase, setActiveCase] = useState<CaseSummary | null>(null);
  const [queued, setQueued] = useState<QueuedOfflineEvent[]>([]);
  const [browserOffline, setBrowserOffline] = useState(false);

  const [visitType, setVisitType] = useState<"FIELD_VISIT" | "PHONE_CALL">("FIELD_VISIT");
  const [noteLang, setNoteLang] = useState("hi");
  const [noteText, setNoteText] = useState("");
  const [gps, setGps] = useState<{ lat: number; lng: number } | null>(null);
  const [listening, setListening] = useState(false);

  const [ptpAmount, setPtpAmount] = useState("");
  const [ptpDate, setPtpDate] = useState(
    new Date(Date.now() + 86400000).toISOString().slice(0, 10)
  );
  const [payMethod, setPayMethod] = useState<"UPI" | "CASH_FIELD" | "PAYMENT_LINK">("UPI");
  const [disputeReason, setDisputeReason] = useState("");
  const [toast, setToast] = useState<{ type: "ok" | "err" | "warn"; msg: string } | null>(null);
  const [syncing, setSyncing] = useState(false);

  const effectiveOffline = browserOffline || isOfflineSimulated;

  const refreshQueue = useCallback(async () => {
    const items = await offlineDb.queuedEvents.toArray();
    setQueued(items);
  }, []);

  const loadWorklist = useCallback(async () => {
    const agentParam = user.role === "AGENT" ? undefined : selectedAgentId;
    if (effectiveOffline) {
      const cached = await getCachedWorklistCases();
      setCases(cached);
      if (cached.length > 0 && !activeCase) setActiveCase(cached[0]);
      return;
    }
    try {
      const data = await api.getWorklist(user, agentParam);
      setCases(data);
      await cacheWorklistCases(data);
      if (data.length > 0) {
        setActiveCase((prev) => data.find((c) => c.id === prev?.id) || data[0]);
      } else {
        setActiveCase(null);
      }
    } catch {
      const cached = await getCachedWorklistCases();
      setCases(cached);
      if (cached.length > 0) setActiveCase(cached[0]);
    }
  }, [user, selectedAgentId, effectiveOffline, activeCase]);

  useEffect(() => {
    if (user.role === "AGENT") setSelectedAgentId(user.id);
  }, [user]);

  useEffect(() => {
    setBrowserOffline(typeof navigator !== "undefined" ? !navigator.onLine : false);
    const goOffline = () => setBrowserOffline(true);
    const goOnline = () => setBrowserOffline(false);
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
    };
  }, []);

  useEffect(() => {
    loadWorklist();
    refreshQueue();
  }, [loadWorklist, refreshQueue]);

  useEffect(() => {
    if (activeCase) {
      setPtpAmount(String(activeCase.emi_amount));
      const fallback = CITY_DEFAULT_GPS[activeCase.city] || [19.076, 72.8777];
      setGps({ lat: fallback[0], lng: fallback[1] });
    }
  }, [activeCase]);

  const handleSyncNow = async () => {
    if (effectiveOffline) {
      setToast({ type: "warn", msg: "Still offline — reconnect before syncing queued events." });
      return;
    }
    const items = await offlineDb.queuedEvents.toArray();
    if (items.length === 0) return;
    setSyncing(true);
    try {
      const res = await api.offlineSync(
        user,
        items.map((i) => ({ kind: i.kind, payload: i.payload }))
      );
      await offlineDb.queuedEvents.clear();
      await refreshQueue();
      await loadWorklist();
      onDataChanged();
      setToast({
        type: "ok",
        msg: `Synced ${res.synced_count} offline event(s) (${res.deduplicated_count} duplicate UUIDs safely ignored).`,
      });
    } catch (e) {
      setToast({ type: "err", msg: e instanceof Error ? e.message : "Sync failed" });
    } finally {
      setSyncing(false);
    }
  };

  // Auto-sync when returning online with queued items
  useEffect(() => {
    if (!effectiveOffline && queued.length > 0 && !syncing) {
      handleSyncNow();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effectiveOffline]);

  const captureDeviceGps = () => {
    if (typeof navigator !== "undefined" && navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setGps({ lat: Number(pos.coords.latitude.toFixed(5)), lng: Number(pos.coords.longitude.toFixed(5)) });
          setToast({ type: "ok", msg: "GPS coordinates stamped from device sensor." });
        },
        () => {
          if (activeCase) {
            const fallback = CITY_DEFAULT_GPS[activeCase.city] || [19.076, 72.8777];
            setGps({ lat: fallback[0], lng: fallback[1] });
            setToast({ type: "warn", msg: `Using ${activeCase.city} field sector GPS coordinates.` });
          }
        }
      );
    }
  };

  const toggleVoiceCapture = () => {
    const win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
    };
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      setToast({
        type: "warn",
        msg: "Web Speech API unavailable in this browser — tap a multilingual sample phrase below or type directly.",
      });
      return;
    }
    const rec = new SpeechRec();
    const langMap: Record<string, string> = {
      hi: "hi-IN",
      mr: "mr-IN",
      ta: "ta-IN",
      en: "en-IN",
    };
    rec.lang = langMap[noteLang] || "en-IN";
    rec.interimResults = false;
    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript || "";
      setNoteText((prev) => (prev ? `${prev} ${transcript}` : transcript));
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    setListening(true);
    rec.start();
  };

  const submitCheckIn = async () => {
    if (!activeCase) return;
    const payload = {
      client_event_uuid: crypto.randomUUID(),
      case_id: activeCase.id,
      visit_type: visitType,
      gps_lat: gps?.lat ?? null,
      gps_lng: gps?.lng ?? null,
      checked_in_at: new Date().toISOString(),
      note_text: noteText.trim() || "Field check-in verified",
      note_language: noteLang,
    };

    if (effectiveOffline) {
      await enqueueOfflineEvent("CHECK_IN", `${activeCase.account_no} GPS Check-in`, payload);
      await refreshQueue();
      setNoteText("");
      setToast({
        type: "warn",
        msg: `Saved offline in IndexedDB (UUID ${payload.client_event_uuid.slice(0, 8)}). Will sync on reconnect.`,
      });
      return;
    }

    try {
      await api.checkIn(user, payload);
      setNoteText("");
      await loadWorklist();
      onDataChanged();
      setToast({ type: "ok", msg: `GPS Check-in & sentiment saved for ${activeCase.account_no}.` });
    } catch (e) {
      setToast({ type: "err", msg: e instanceof Error ? e.message : "Check-in failed" });
    }
  };

  const submitPtp = async () => {
    if (!activeCase || !ptpAmount) return;
    const payload = {
      client_event_uuid: crypto.randomUUID(),
      case_id: activeCase.id,
      promised_amount: Number(ptpAmount),
      promised_date: ptpDate,
    };

    if (effectiveOffline) {
      await enqueueOfflineEvent("PTP", `${activeCase.account_no} PTP ₹${ptpAmount}`, payload);
      await refreshQueue();
      setToast({
        type: "warn",
        msg: `Promise-to-Pay queued offline in IndexedDB (UUID ${payload.client_event_uuid.slice(0, 8)}).`,
      });
      return;
    }

    try {
      await api.createPtp(user, payload);
      await loadWorklist();
      onDataChanged();
      setToast({ type: "ok", msg: `Promise-to-Pay logged for ${activeCase.account_no}.` });
    } catch (e) {
      setToast({ type: "err", msg: e instanceof Error ? e.message : "PTP failed" });
    }
  };

  const submitOnSpotPayment = async () => {
    if (!activeCase || effectiveOffline) {
      setToast({ type: "warn", msg: "Online gateway connection required to initiate payment." });
      return;
    }
    try {
      const pay = await api.initiatePayment(user, activeCase.id, activeCase.emi_amount, payMethod);
      onDataChanged();
      setToast({
        type: "ok",
        msg: `Payment INITIATED (${pay.gateway_txn_id}). Awaiting gateway webhook confirmation before closing case.`,
      });
    } catch (e) {
      setToast({ type: "err", msg: e instanceof Error ? e.message : "Payment initiation failed" });
    }
  };

  const submitDispute = async () => {
    if (!activeCase || !disputeReason.trim() || effectiveOffline) return;
    try {
      await api.flagDispute(user, activeCase.id, disputeReason.trim());
      setDisputeReason("");
      await loadWorklist();
      onDataChanged();
      setToast({ type: "ok", msg: `Dispute routed to L1 Manager for ${activeCase.account_no}.` });
    } catch (e) {
      setToast({ type: "err", msg: e instanceof Error ? e.message : "Dispute failed" });
    }
  };

  return (
    <div className="space-y-4">
      {/* Mobile-first Offline & Sync Control Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-stone-200 bg-white p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold ${
              effectiveOffline
                ? "bg-amber-500/20 text-amber-300"
                : "bg-emerald-500/15 text-emerald-300"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${effectiveOffline ? "bg-amber-400" : "bg-emerald-400"}`}
            />
            {effectiveOffline ? "OFFLINE MODE (IndexedDB Active)" : "ONLINE · Live Sync"}
          </div>

          {user.role !== "AGENT" && (
            <select
              value={selectedAgentId}
              onChange={(e) => setSelectedAgentId(e.target.value)}
              className="rounded-lg border border-stone-300 bg-[#FAF8F5] px-3 py-1.5 text-xs text-stone-800"
            >
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  Viewing Queue: {a.name}
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={onToggleOfflineSim}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              isOfflineSimulated
                ? "border-amber-500/60 bg-amber-500/20 text-amber-200"
                : "border-stone-300 bg-stone-100 text-stone-800 hover:bg-slate-700"
            }`}
          >
            <WifiOff className="h-3.5 w-3.5" />
            {isOfflineSimulated ? "Reconnect Online" : "Simulate Offline Mode"}
          </button>

          <button
            onClick={handleSyncNow}
            disabled={syncing || queued.length === 0 || effectiveOffline}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-40"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            Sync Queue ({queued.length})
          </button>
        </div>
      </div>

      {toast && (
        <div
          className={`flex items-center justify-between rounded-xl border px-4 py-2.5 text-xs ${
            toast.type === "ok"
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              : toast.type === "warn"
              ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
              : "border-rose-500/40 bg-rose-500/10 text-rose-200"
          }`}
        >
          <span>{toast.msg}</span>
          <button onClick={() => setToast(null)} className="ml-4 underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left: Prioritized Mobile Worklist */}
        <div className="space-y-2.5 lg:col-span-5">
          <div className="flex items-center justify-between px-1">
            <h3 className="text-sm font-semibold text-stone-900">
              Prioritized Field Worklist ({cases.length})
            </h3>
            <span className="text-[11px] text-stone-600">Sorted by Risk Score</span>
          </div>
          <div className="max-h-[680px] space-y-2.5 overflow-y-auto pr-1">
            {cases.map((c) => {
              const selected = activeCase?.id === c.id;
              return (
                <div
                  key={c.id}
                  onClick={() => setActiveCase(c)}
                  className={`cursor-pointer rounded-2xl border p-4 transition ${
                    selected
                      ? "border-sky-500 bg-white shadow-lg shadow-sky-500/10"
                      : "border-stone-200 bg-white/60 hover:border-stone-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs text-sky-300">{c.account_no}</span>
                      {c.is_default && (
                        <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">
                          DEFAULT
                        </span>
                      )}
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                        c.risk_score >= 70
                          ? "bg-rose-500/20 text-rose-300"
                          : c.risk_score >= 50
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-emerald-500/20 text-emerald-300"
                      }`}
                    >
                      Risk {c.risk_score}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between">
                    <div className="font-semibold text-stone-900">{c.borrower_name}</div>
                    <div className="font-semibold text-stone-900">
                      ₹{c.overdue_amount.toLocaleString("en-IN")}
                    </div>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-stone-600">
                    <span>
                      {c.city} · Pin {c.pincode} · {c.dpd} DPD
                    </span>
                    <span className="rounded bg-stone-100 px-2 py-0.5 text-[10px] text-stone-700">
                      {c.status}
                    </span>
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-emerald-300">
                    <span className="truncate">{c.next_best_action}</span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenCase(c.id);
                      }}
                      className="ml-2 inline-flex shrink-0 items-center gap-1 rounded bg-stone-100 px-2 py-0.5 text-stone-800 hover:bg-slate-700"
                    >
                      <Eye className="h-3 w-3" /> Trail
                    </button>
                  </div>
                </div>
              );
            })}
            {cases.length === 0 && (
              <div className="rounded-2xl border border-dashed border-stone-200 p-8 text-center text-xs text-stone-600">
                No active field cases assigned to this agent.
              </div>
            )}
          </div>
        </div>

        {/* Right: Field Action Console */}
        <div className="space-y-4 lg:col-span-7">
          {activeCase ? (
            <>
              <div className="rounded-2xl border border-stone-200 bg-white p-3.5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-stone-900">
                      {activeCase.borrower_name} ({activeCase.account_no})
                    </h3>
                    <p className="text-xs text-stone-600">
                      {activeCase.loan_type} · Phone:{" "}
                      <span className="font-mono text-amber-300">{activeCase.phone_masked}</span> · Sentiment:{" "}
                      <span className="font-semibold text-stone-800">{activeCase.sentiment_label}</span>
                    </p>
                  </div>
                  <button
                    onClick={() => onOpenCase(activeCase.id)}
                    className="rounded-lg border border-stone-300 bg-stone-100 px-3 py-1.5 text-xs text-stone-900 hover:bg-slate-700"
                  >
                    View Shared Record
                  </button>
                </div>

                {/* GPS + Multilingual Note Capture */}
                <div className="mt-4 space-y-3 rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-300">
                      <MapPin className="h-4 w-4" /> Step 1: GPS Check-In & Multilingual Voice Note
                    </span>
                    <button
                      type="button"
                      onClick={captureDeviceGps}
                      className="rounded bg-stone-100 px-2.5 py-1 text-[11px] text-stone-800 hover:bg-slate-700"
                    >
                      GPS: {gps ? `${gps.lat}, ${gps.lng}` : "Tap to Stamp"}
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={visitType}
                      onChange={(e) => setVisitType(e.target.value as "FIELD_VISIT" | "PHONE_CALL")}
                      className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs text-stone-900"
                    >
                      <option value="FIELD_VISIT">Doorstep Field Visit</option>
                      <option value="PHONE_CALL">Phone Call Log</option>
                    </select>
                    <select
                      value={noteLang}
                      onChange={(e) => setNoteLang(e.target.value)}
                      className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs text-stone-900"
                    >
                      <option value="hi">Hindi (hi-IN)</option>
                      <option value="mr">Marathi (mr-IN)</option>
                      <option value="ta">Tamil (ta-IN)</option>
                      <option value="en">English (en-IN)</option>
                    </select>
                  </div>

                  <div className="relative">
                    <textarea
                      rows={2}
                      value={noteText}
                      onChange={(e) => setNoteText(e.target.value)}
                      placeholder="Record borrower's statement (reason, promised date, circumstances)..."
                      className="w-full rounded-lg border border-stone-300 bg-white p-3 pr-12 text-xs text-stone-900 placeholder:text-stone-500"
                    />
                    <button
                      type="button"
                      onClick={toggleVoiceCapture}
                      title="Multilingual Speech-to-Text"
                      className={`absolute right-2.5 top-2.5 rounded-lg p-2 ${
                        listening
                          ? "bg-rose-500 text-stone-900 animate-pulse"
                          : "bg-stone-100 text-sky-300 hover:bg-slate-700"
                      }`}
                    >
                      {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {VOICE_PRESETS.map((p) => (
                      <button
                        key={p.label}
                        type="button"
                        onClick={() => {
                          setNoteLang(p.lang);
                          setNoteText(p.text);
                        }}
                        className="rounded-full border border-stone-300 bg-white px-2.5 py-1 text-[11px] text-stone-700 hover:border-sky-500/60 hover:text-stone-900"
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>

                  <button
                    type="button"
                    onClick={submitCheckIn}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 py-2.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    {effectiveOffline ? "Queue GPS Check-In Offline" : "Submit GPS Check-In & Analyze Sentiment"}
                  </button>
                </div>

                {/* Step 2: Promise-to-Pay & On-Spot Payment */}
                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <div className="space-y-2.5 rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
                    <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                      <CalendarClock className="h-4 w-4" /> Log Promise-to-Pay (PTP)
                    </div>
                    <input
                      type="number"
                      value={ptpAmount}
                      onChange={(e) => setPtpAmount(e.target.value)}
                      placeholder="Amount (INR)"
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs text-stone-900"
                    />
                    <input
                      type="date"
                      value={ptpDate}
                      onChange={(e) => setPtpDate(e.target.value)}
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs text-stone-900"
                    />
                    <button
                      type="button"
                      onClick={submitPtp}
                      className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-amber-500 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {effectiveOffline ? "Queue PTP Offline" : "Log Promise-to-Pay"}
                    </button>
                  </div>

                  <div className="space-y-2.5 rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4">
                    <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-300">
                      <CreditCard className="h-4 w-4" /> On-Spot Payment Capture
                    </div>
                    <select
                      value={payMethod}
                      onChange={(e) => setPayMethod(e.target.value as typeof payMethod)}
                      className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-xs text-stone-900"
                    >
                      <option value="UPI">Field UPI QR (₹{activeCase.emi_amount.toLocaleString("en-IN")})</option>
                      <option value="CASH_FIELD">Cash Receipt (₹{activeCase.emi_amount.toLocaleString("en-IN")})</option>
                      <option value="PAYMENT_LINK">Send Payment Link</option>
                    </select>
                    <div className="text-[11px] text-stone-600">
                      Case closes to PAID only after gateway webhook confirmation.
                    </div>
                    <button
                      type="button"
                      onClick={submitOnSpotPayment}
                      disabled={effectiveOffline}
                      className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-500 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-40"
                    >
                      Initiate ₹{activeCase.emi_amount.toLocaleString("en-IN")} Capture
                    </button>
                  </div>
                </div>

                {/* Dispute Routing */}
                <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3">
                  <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
                  <input
                    type="text"
                    value={disputeReason}
                    onChange={(e) => setDisputeReason(e.target.value)}
                    placeholder="Borrower disputes debit/charges? Enter reason to route to L1 Manager..."
                    className="flex-1 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs text-stone-900"
                  />
                  <button
                    type="button"
                    onClick={submitDispute}
                    disabled={!disputeReason.trim() || effectiveOffline}
                    className="rounded-lg bg-rose-500/85 px-3 py-1.5 text-xs font-semibold text-stone-900 hover:bg-rose-500 disabled:opacity-40"
                  >
                    Route Dispute
                  </button>
                </div>
              </div>

              {queued.length > 0 && (
                <div className="rounded-2xl border border-amber-500/40 bg-amber-500/5 p-4">
                  <h4 className="text-xs font-semibold text-amber-300">
                    Offline IndexedDB Outbox ({queued.length} pending)
                  </h4>
                  <ul className="mt-2 space-y-1 text-xs text-stone-700">
                    {queued.map((q) => (
                      <li key={q.id} className="flex items-center justify-between font-mono text-[11px]">
                        <span>
                          [{q.kind}] {q.label}
                        </span>
                        <span className="text-amber-400">{q.client_event_uuid.slice(0, 12)}…</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          ) : (
            <div className="rounded-2xl border border-stone-200 bg-white p-8 text-center text-sm text-stone-600">
              Select an overdue account from the prioritized worklist.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
