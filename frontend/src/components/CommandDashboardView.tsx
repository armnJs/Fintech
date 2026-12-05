"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import {
  TrendingUp,
  Trophy,
  MapPin,
  BrainCircuit,
  Shield,
  Layers,
  CheckCircle2,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  AuditLog,
  FieldMapPoint,
  LeaderboardEntry,
  OverviewMetrics,
  SentimentCity,
  SentimentState,
  User,
} from "@/lib/types";

const IndiaLeafletMap = dynamic(() => import("./IndiaLeafletMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[340px] items-center justify-center rounded-xl border border-stone-200 bg-[#FAF8F5] text-xs text-stone-600">
      Loading OpenStreetMap...
    </div>
  ),
});

const IndiaChoroplethMap = dynamic(() => import("./IndiaChoroplethMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[340px] items-center justify-center rounded-xl border border-stone-200 bg-[#FAF8F5] text-xs text-stone-600">
      Loading India Sentiment Map...
    </div>
  ),
});

interface Props {
  user: User;
  refreshTick: number;
}

export function CommandDashboardView({ user, refreshTick }: Props) {
  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [geo, setGeo] = useState<{ cities: SentimentCity[]; states: SentimentState[] }>({
    cities: [],
    states: [],
  });
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [fieldPoints, setFieldPoints] = useState<FieldMapPoint[]>([]);
  const [learning, setLearning] = useState<{
    current_weights: Record<string, number>;
    events: {
      id: string;
      outcome_type: string;
      delta_summary: string;
      manager_reviewed: boolean;
      created_at: string;
    }[];
  } | null>(null);
  const [audits, setAudits] = useState<AuditLog[]>([]);
  const [scalability, setScalability] = useState<
    { stage: string; target_scale: string; architecture: string }[]
  >([]);
  const [mapMode, setMapMode] = useState<"sentiment" | "gps">("sentiment");

  const loadAll = useCallback(async () => {
    try {
      const [ov, g, lb, fp, lr, au, sc] = await Promise.all([
        api.getOverview(user),
        api.getSentimentGeo(user),
        api.getLeaderboard(user),
        api.getFieldMap(user),
        api.getLearning(user),
        api.getAuditLogs(user, 25),
        api.getScalability(user),
      ]);
      setOverview(ov);
      setGeo(g);
      setLeaderboard(lb);
      setFieldPoints(fp);
      setLearning(lr);
      setAudits(au);
      setScalability(sc.stages);
    } catch {
      // handled gracefully
    }
  }, [user]);

  useEffect(() => {
    loadAll();
  }, [loadAll, refreshTick]);

  const handleApproveLearning = async (id: string) => {
    await api.approveLearning(user, id);
    loadAll();
  };

  return (
    <div className="space-y-5">
      {/* KPI Strip */}
      {overview && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-2xl border border-stone-200 bg-white p-4">
            <div className="text-xs text-stone-600">Collection Rate</div>
            <div className="mt-1 text-2xl font-bold text-emerald-400">
              {overview.collection_rate_pct}%
            </div>
            <div className="mt-1 text-[11px] text-stone-600">
              {overview.paid_cases} / {overview.total_cases} accounts paid
            </div>
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-4">
            <div className="text-xs text-stone-600">Recovered vs Outstanding</div>
            <div className="mt-1 text-xl font-bold text-stone-900">
              ₹{overview.recovered_amount.toLocaleString("en-IN")}
            </div>
            <div className="mt-1 text-[11px] text-amber-300">
              Outstanding: ₹{overview.outstanding_amount.toLocaleString("en-IN")}
            </div>
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-4">
            <div className="text-xs text-stone-600">Cost per Recovery</div>
            <div className="mt-1 text-2xl font-bold text-sky-400">
              ₹{overview.cost_per_recovery_inr.toLocaleString("en-IN")}
            </div>
            <div className="mt-1 text-[11px] text-stone-600">
              {overview.field_visit_count} visits · {overview.nudges_sent_count} nudges
            </div>
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-4">
            <div className="text-xs text-stone-600">Channel Split</div>
            <div className="mt-1 text-xl font-bold text-stone-900">
              {overview.field_channel_cases} Field / {overview.digital_channel_cases} Digital
            </div>
            <div className="mt-1 text-[11px] text-stone-600">
              Defaults flagged: {overview.default_cases}
            </div>
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-4">
            <div className="text-xs text-stone-600">Escalations & Disputes</div>
            <div className="mt-1 text-2xl font-bold text-rose-400">
              {overview.escalated_cases + overview.disputed_cases}
            </div>
            <div className="mt-1 text-[11px] text-stone-600">
              {overview.broken_ptps} broken PTPs · {overview.disputed_cases} disputes
            </div>
          </div>
        </div>
      )}

      {/* 2-Column Main Grid: Left (7 cols) India Sentiment/GPS Map | Right (5 cols) Stacked Ageing + Top Agents */}
      <div className="grid gap-3 lg:grid-cols-12">
        <div className="rounded-xl border border-stone-200 bg-white p-3.5 lg:col-span-7">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
              <MapPin className="h-4 w-4 text-emerald-700" />
              {mapMode === "sentiment"
                ? "City & State Repayment Sentiment"
                : "Live GPS Field Visit Verification"}
            </div>
            <div className="flex gap-1.5">
              <button
                onClick={() => setMapMode("sentiment")}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                  mapMode === "sentiment"
                    ? "bg-emerald-700 text-white"
                    : "bg-stone-100 text-stone-700"
                }`}
              >
                Sentiment Map
              </button>
              <button
                onClick={() => setMapMode("gps")}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                  mapMode === "gps"
                    ? "bg-amber-700 text-white"
                    : "bg-stone-100 text-stone-700"
                }`}
              >
                GPS Check-ins ({fieldPoints.length})
              </button>
            </div>
          </div>

          {mapMode === "sentiment" ? (
            <IndiaChoroplethMap states={geo.states} cities={geo.cities} />
          ) : (
            <IndiaLeafletMap
              mode="gps"
              fieldPoints={fieldPoints}
              sentimentCities={geo.cities}
            />
          )}
        </div>

        <div className="flex flex-col gap-3 lg:col-span-5">
          {/* Ageing Bucket Horizontal Stacked Bar Chart */}
          <div className="rounded-xl border border-stone-200 bg-white p-3.5">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
                <TrendingUp className="h-4 w-4 text-amber-700" /> Ageing Buckets (Field vs Digital)
              </div>
              <span className="text-[11px] text-stone-500">₹ Overdue</span>
            </div>
            <div className="h-[175px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  layout="vertical"
                  data={(overview?.ageing_buckets || []).map((b) => {
                    const total = overview?.total_cases || 1;
                    const fieldRatio = (overview?.field_channel_cases || 0) / total;
                    const fieldAmt = Math.round(b.amount * fieldRatio);
                    const digitalAmt = Math.max(0, Math.round(b.amount - fieldAmt));
                    return {
                      bucket: b.bucket,
                      Field: fieldAmt,
                      "Digital Self-Cure": digitalAmt,
                    };
                  })}
                  margin={{ top: 4, right: 12, left: 0, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e2d8" />
                  <XAxis type="number" stroke="#78716c" fontSize={10} />
                  <YAxis type="category" dataKey="bucket" stroke="#57534e" fontSize={11} width={44} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      borderColor: "#e7e2d8",
                      color: "#1c1917",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="Field" stackId="a" fill="#b45309" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="Digital Self-Cure" stackId="a" fill="#047857" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Compact Top Field Agents Leaderboard */}
          <div className="rounded-xl border border-stone-200 bg-white p-3.5">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
                <Trophy className="h-4 w-4 text-amber-700" /> Top Field Agents
              </div>
              <span className="text-[11px] text-stone-500">Recovered</span>
            </div>
            <div className="space-y-2">
              {leaderboard.slice(0, 4).map((a) => {
                const maxRec = Math.max(1, ...leaderboard.map((x) => x.recovered_amount));
                const pct = Math.min(100, Math.round((a.recovered_amount / maxRec) * 100));
                return (
                  <div key={a.agent_id} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-stone-900">
                        #{a.rank} {a.name}
                      </span>
                      <span className="font-mono font-semibold text-emerald-700">
                        ₹{a.recovered_amount.toLocaleString("en-IN")}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-100">
                      <div
                        className="h-full rounded-full bg-emerald-700"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
              {leaderboard.length === 0 && (
                <div className="text-xs text-stone-500">No agent recovery data yet.</div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* State Sentiment Rollup & Real-Data Agent Leaderboard */}
      <div className="grid gap-3.5 lg:grid-cols-2">
        <div className="rounded-2xl border border-stone-200 bg-white p-3.5">
          <h3 className="text-sm font-semibold text-stone-900">State-Level Repayment Sentiment Rollup</h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-stone-200 text-[11px] uppercase text-stone-600">
                <tr>
                  <th className="py-2">State</th>
                  <th className="py-2">Cases</th>
                  <th className="py-2">+ / ~ / -</th>
                  <th className="py-2">Mood</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {geo.states.map((s) => (
                  <tr key={s.state}>
                    <td className="py-2 font-medium text-stone-900">{s.state}</td>
                    <td className="py-2 text-stone-700">{s.cases}</td>
                    <td className="py-2 text-stone-700">
                      <span className="text-emerald-400">{s.positive}</span> /{" "}
                      <span className="text-amber-300">{s.neutral}</span> /{" "}
                      <span className="text-rose-400">{s.negative}</span>
                    </td>
                    <td className="py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                          s.overall_mood === "POSITIVE"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : s.overall_mood === "NEGATIVE"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {s.overall_mood} ({s.avg_score})
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-2xl border border-stone-200 bg-white p-3.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
            <Trophy className="h-4 w-4 text-amber-400" /> Agent Performance Leaderboard (Real Data)
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-stone-200 text-[11px] uppercase text-stone-600">
                <tr>
                  <th className="py-2">#</th>
                  <th className="py-2">Agent</th>
                  <th className="py-2">Recovered</th>
                  <th className="py-2">Paid / Assigned</th>
                  <th className="py-2">Visits</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {leaderboard.map((a) => (
                  <tr key={a.agent_id}>
                    <td className="py-2 font-bold text-amber-300">#{a.rank}</td>
                    <td className="py-2">
                      <div className="font-medium text-stone-900">{a.name.split(" (")[0]}</div>
                      <div className="text-[11px] text-stone-600">{a.region_city}</div>
                    </td>
                    <td className="py-2 font-semibold text-emerald-300">
                      ₹{a.recovered_amount.toLocaleString("en-IN")}
                    </td>
                    <td className="py-2 text-stone-700">
                      {a.paid_cases} / {a.assigned_cases} ({a.resolution_rate_pct}%)
                    </td>
                    <td className="py-2 text-stone-700">{a.field_checkins}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Explainable Learning Loop + Audit Trail + Scalability Plan */}
      <div className="grid gap-3.5 lg:grid-cols-2">
        <div className="rounded-2xl border border-stone-200 bg-white p-3.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
            <BrainCircuit className="h-4 w-4 text-purple-400" /> Explainable Risk Learning Loop
          </div>
          {learning && (
            <>
              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(learning.current_weights).map(([k, v]) => (
                  <span
                    key={k}
                    className="rounded-lg border border-stone-300 bg-[#FAF8F5] px-2.5 py-1 font-mono text-[11px] text-purple-300"
                  >
                    {k}: {(v * 100).toFixed(1)}%
                  </span>
                ))}
              </div>
              <div className="mt-3 max-h-56 space-y-2 overflow-y-auto">
                {learning.events.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex items-start justify-between gap-2 rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-3 text-xs"
                  >
                    <div>
                      <span className="font-mono text-[11px] font-semibold text-sky-300">
                        {ev.outcome_type}
                      </span>
                      <p className="mt-0.5 text-stone-700">{ev.delta_summary}</p>
                    </div>
                    {ev.manager_reviewed ? (
                      <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-emerald-400">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Reviewed
                      </span>
                    ) : (
                      (user.role === "L1_MGR" || user.role === "L2_MGR") && (
                        <button
                          onClick={() => handleApproveLearning(ev.id)}
                          className="shrink-0 rounded bg-purple-500/20 px-2 py-1 text-[11px] text-purple-200 hover:bg-purple-500/30"
                        >
                          Approve
                        </button>
                      )
                    )}
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        <div className="rounded-2xl border border-stone-200 bg-white p-3.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
            <Shield className="h-4 w-4 text-sky-400" /> Immutable Compliance & Audit Stream
          </div>
          <div className="mt-3 max-h-64 space-y-2 overflow-y-auto">
            {audits.map((a) => (
              <div key={a.id} className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-sky-300">{a.action}</span>
                  <span className="text-[11px] text-stone-600">
                    {a.actor_role} · {new Date(a.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                {a.new_state && (
                  <div className="mt-1 truncate font-mono text-[11px] text-stone-600">
                    {JSON.stringify(a.new_state)}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Scalability Blueprint */}
      <div className="rounded-2xl border border-stone-200 bg-white p-3.5">
        <div className="flex items-center gap-2 text-sm font-semibold text-stone-900">
          <Layers className="h-4 w-4 text-emerald-400" /> Multi-Region & Multi-Portfolio Rollout Plan
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          {scalability.map((s) => (
            <div key={s.stage} className="rounded-xl border border-stone-200 bg-[#FAF8F5]/60 p-4 text-xs">
              <div className="font-semibold text-emerald-300">{s.stage}</div>
              <div className="mt-1 font-medium text-stone-900">{s.target_scale}</div>
              <p className="mt-1.5 text-stone-600">{s.architecture}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
