"use client";

import { useState } from "react";
import { Upload, Sparkles, CheckCircle2, AlertCircle, Eye, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { CaseSummary, User } from "@/lib/types";

interface Props {
  user: User;
  cases: CaseSummary[];
  agents: User[];
  onOpenCase: (caseId: string) => void;
  onRefresh: () => void;
}

export function IntakeRoutingView({ user, cases, agents, onOpenCase, onRefresh }: Props) {
  const [channelFilter, setChannelFilter] = useState<string>("ALL");
  const [search, setSearch] = useState("");
  const [ingesting, setIngesting] = useState(false);
  const [intakeReport, setIntakeReport] = useState<{
    created_count: number;
    duplicate_count: number;
    rejected_duplicates: { row: number; account_no: string; reason: string }[];
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canManage = user.role !== "AGENT";
  const canReassign = user.role === "L1_MGR" || user.role === "L2_MGR";

  const handleLoadSample = async () => {
    setIngesting(true);
    setError(null);
    try {
      const res = await api.ingestSampleCsv(user);
      setIntakeReport(res);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "CSV intake failed");
    } finally {
      setIngesting(false);
    }
  };

  const handleFileUpload = async (file: File) => {
    setIngesting(true);
    setError(null);
    try {
      const res = await api.uploadCsv(user, file);
      setIntakeReport(res);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setIngesting(false);
    }
  };

  const handleReassign = async (caseId: string, agentId: string) => {
    if (!agentId) return;
    try {
      await api.reassignCase(user, caseId, agentId);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reassignment failed");
    }
  };

  const handleResolveDispute = async (caseId: string) => {
    try {
      await api.resolveDispute(user, caseId);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to resolve dispute");
    }
  };

  const filtered = cases.filter((c) => {
    if (channelFilter !== "ALL" && channelFilter !== "DISPUTED" && c.channel !== channelFilter) return false;
    if (channelFilter === "DISPUTED" && c.status !== "DISPUTED") return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        c.account_no.toLowerCase().includes(q) ||
        c.borrower_name.toLowerCase().includes(q) ||
        c.city.toLowerCase().includes(q) ||
        c.pincode.includes(q)
      );
    }
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-stone-200 bg-white p-3.5">
        <div>
          <h2 className="text-base font-semibold text-stone-900">
            Case Intake, Explainable Scoring & Channel Routing
          </h2>
          <p className="text-xs text-stone-600">
            Strict <code className="text-sky-300">account_no</code> deduplication, dynamic risk ranking,
            configurable default classification, and pin-code/workload agent balancing.
          </p>
        </div>

        {canManage ? (
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-stone-300 bg-stone-100 px-3.5 py-2 text-xs font-medium text-stone-900 hover:bg-slate-700">
              <Upload className="h-4 w-4 text-sky-400" />
              Upload Overdue CSV
              <input
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleFileUpload(f);
                }}
              />
            </label>
            <button
              onClick={handleLoadSample}
              disabled={ingesting}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              {ingesting ? "Ingesting..." : "Load 20-Account Demo CSV (1 Duplicate)"}
            </button>
          </div>
        ) : (
          <span className="rounded-lg bg-amber-500/15 px-3 py-1.5 text-xs text-amber-300">
            Switch to L1/L2 Manager or Exec role to ingest CSV batches
          </span>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {intakeReport && (
        <div className="rounded-2xl border border-sky-500/40 bg-sky-500/10 p-4 text-xs">
          <div className="flex flex-wrap items-center gap-4 font-semibold text-stone-900">
            <span className="inline-flex items-center gap-1.5 text-emerald-300">
              <CheckCircle2 className="h-4 w-4" /> Created {intakeReport.created_count} unique case(s)
            </span>
            <span className="inline-flex items-center gap-1.5 text-amber-300">
              <AlertCircle className="h-4 w-4" /> Rejected {intakeReport.duplicate_count} duplicate(s)
            </span>
          </div>
          {intakeReport.rejected_duplicates.length > 0 && (
            <div className="mt-2 space-y-1 text-stone-700">
              {intakeReport.rejected_duplicates.slice(0, 5).map((d, i) => (
                <div key={i}>
                  • Row {d.row}: <span className="font-mono text-amber-300">{d.account_no}</span> — {d.reason}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "ALL", label: `All Cases (${cases.length})` },
            {
              id: "FIELD_AGENT",
              label: `Field Agent (${cases.filter((c) => c.channel === "FIELD_AGENT").length})`,
            },
            {
              id: "DIGITAL_SELF_CURE",
              label: `Digital Self-Cure (${cases.filter((c) => c.channel === "DIGITAL_SELF_CURE").length})`,
            },
            {
              id: "DISPUTED",
              label: `Disputed (${cases.filter((c) => c.status === "DISPUTED").length})`,
            },
          ].map((f) => (
            <button
              key={f.id}
              onClick={() => setChannelFilter(f.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                channelFilter === f.id
                  ? "bg-sky-500 text-slate-950"
                  : "bg-white text-stone-700 hover:bg-stone-100"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter by account, borrower, city, or pincode..."
          className="w-full max-w-xs rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs text-stone-900"
        />
      </div>

      {/* Unified Queue Table */}
      <div className="overflow-x-auto rounded-2xl border border-stone-200 bg-white">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-stone-200 bg-[#FAF8F5]/60 text-[11px] uppercase text-stone-600">
            <tr>
              <th className="px-4 py-3">Account & Borrower</th>
              <th className="px-4 py-3">Location</th>
              <th className="px-4 py-3">DPD / Overdue</th>
              <th className="px-4 py-3">Explainable Risk</th>
              <th className="px-4 py-3">Channel & Owner</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {filtered.map((c) => (
              <tr key={c.id} className="hover:bg-stone-100/40">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono text-sky-300">{c.account_no}</span>
                    {c.is_default && (
                      <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">
                        DEFAULT
                      </span>
                    )}
                  </div>
                  <div className="font-medium text-stone-900">{c.borrower_name}</div>
                  <div className="font-mono text-[11px] text-amber-300">{c.phone_masked}</div>
                </td>
                <td className="px-4 py-3 text-stone-700">
                  <div>{c.city}, {c.state}</div>
                  <div className="text-[11px] text-stone-500">Pin {c.pincode}</div>
                </td>
                <td className="px-4 py-3">
                  <div className="font-semibold text-stone-900">₹{c.overdue_amount.toLocaleString("en-IN")}</div>
                  <div className="text-[11px] text-stone-600">
                    {c.dpd} DPD ({c.dpd_bucket}) · {c.missed_emis} EMIs
                  </div>
                </td>
                <td className="max-w-xs px-4 py-3">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 font-bold ${
                        c.risk_score >= 70
                          ? "bg-rose-500/20 text-rose-300"
                          : c.risk_score >= 50
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-emerald-500/20 text-emerald-300"
                      }`}
                    >
                      {c.risk_score}
                    </span>
                    <span className="text-[11px] text-stone-600">{c.risk_tier}</span>
                  </div>
                  <div className="mt-1 truncate text-[11px] text-stone-600" title={c.risk_reasons.join(" | ")}>
                    {c.risk_reasons[0]}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                      c.channel === "FIELD_AGENT"
                        ? "bg-indigo-500/20 text-indigo-300"
                        : "bg-teal-500/20 text-teal-300"
                    }`}
                  >
                    {c.channel}
                  </span>
                  {canReassign ? (
                    <select
                      value={c.assigned_agent_id || ""}
                      onChange={(e) => handleReassign(c.id, e.target.value)}
                      className="mt-1.5 block w-44 rounded border border-stone-300 bg-[#FAF8F5] px-2 py-1 text-[11px] text-stone-800"
                    >
                      <option value="">Unassigned (Self-Cure)</option>
                      {agents.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name.split(" (")[0]} ({a.region_city})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <div className="mt-1 text-[11px] text-stone-600">
                      {c.assigned_agent_name || "Automated Track"}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                      c.status === "PAID"
                        ? "bg-emerald-500/20 text-emerald-300"
                        : c.status === "ESCALATED" || c.status === "DISPUTED"
                        ? "bg-rose-500/20 text-rose-300"
                        : "bg-stone-100 text-stone-800"
                    }`}
                  >
                    {c.status}
                  </span>
                  {c.status === "DISPUTED" && canReassign && (
                    <button
                      onClick={() => handleResolveDispute(c.id)}
                      className="mt-1.5 flex items-center gap-1 rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] text-emerald-300 hover:bg-emerald-500/30"
                    >
                      <ShieldCheck className="h-3 w-3" /> Resolve
                    </button>
                  )}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => onOpenCase(c.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-stone-100 px-2.5 py-1.5 text-xs text-stone-900 hover:bg-slate-700"
                  >
                    <Eye className="h-3.5 w-3.5" /> Inspect
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
