"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Smartphone,
  FileSpreadsheet,
  Send,
  BarChart3,
  ShieldCheck,
  UserCheck,
  RefreshCw,
  Menu,
  X,
  LogIn,
  LogOut,
} from "lucide-react";
import { api, getStoredToken, loginUser, logoutUser } from "@/lib/api";
import type { CaseSummary, User } from "@/lib/types";
import { AgentPwaView } from "@/components/AgentPwaView";
import { IntakeRoutingView } from "@/components/IntakeRoutingView";
import { SelfCurePaymentsView } from "@/components/SelfCurePaymentsView";
import { CommandDashboardView } from "@/components/CommandDashboardView";
import { CaseDetailModal } from "@/components/CaseDetailModal";
import { SyncPill } from "@/components/SyncPill";

type TabId = "agent" | "intake" | "selfcure" | "dashboard";

export default function RecoverIQApp() {
  const [users, setUsers] = useState<User[]>([]);
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [tab, setTab] = useState<TabId>("dashboard");
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [isOfflineSimulated, setIsOfflineSimulated] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [apiError, setApiError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loginBusy, setLoginBusy] = useState(false);

  useEffect(() => {
    setIsAuthenticated(Boolean(getStoredToken()));
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
  }, []);

  useEffect(() => {
    api
      .getUsers()
      .then((list) => {
        setUsers(list);
        const exec = list.find((u) => u.role === "L1_MGR") || list[0];
        if (exec) setCurrentUser(exec);
        setApiError(null);
      })
      .catch((e) =>
        setApiError(
          e instanceof Error
            ? `Backend API unreachable (${e.message}). Start FastAPI on port 8000.`
            : "Backend API unreachable."
        )
      );
  }, []);

  const refreshCases = useCallback(async () => {
    if (!currentUser || isOfflineSimulated) return;
    try {
      const list = await api.getCases(currentUser);
      setCases(list);
      setRefreshTick((t) => t + 1);
      setApiError(null);
    } catch (e) {
      setApiError(e instanceof Error ? e.message : "Failed to load cases");
    }
  }, [currentUser, isOfflineSimulated]);

  useEffect(() => {
    refreshCases();
  }, [refreshCases]);

  useEffect(() => {
    if (!currentUser || isOfflineSimulated) return;
    const id = setInterval(() => {
      setRefreshTick((t) => t + 1);
    }, 5000);
    return () => clearInterval(id);
  }, [currentUser, isOfflineSimulated]);

  const agents = useMemo(() => users.filter((u) => u.role === "AGENT"), [users]);

  const handleUserChange = (userId: string) => {
    const found = users.find((u) => u.id === userId);
    if (!found) return;
    setCurrentUser(found);
    if (found.role === "AGENT") {
      setTab("agent");
    } else if (found.role === "EXEC") {
      setTab("dashboard");
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    setLoginBusy(true);
    try {
      const res = await loginUser(loginUsername.trim(), loginPassword);
      setCurrentUser(res.user);
      setIsAuthenticated(true);
      setAuthModalOpen(false);
      setLoginPassword("");
      if (res.user.role === "AGENT") {
        setTab("agent");
      } else if (res.user.role === "EXEC") {
        setTab("dashboard");
      }
      await refreshCases();
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setLoginBusy(false);
    }
  };

  const handleLogout = async () => {
    await logoutUser();
    setIsAuthenticated(false);
    await refreshCases();
  };

  const fillDemoCredentials = () => {
    setLoginUsername("l1_mgr@recoveriq.local");
    setLoginPassword("demo1234");
    setLoginError(null);
  };

  const tabs: { id: TabId; label: string; icon: typeof Smartphone; roles: string[] }[] = [
    { id: "dashboard", label: "Command Center", icon: BarChart3, roles: ["L1_MGR", "L2_MGR", "EXEC"] },
    { id: "intake", label: "Intake & Routing", icon: FileSpreadsheet, roles: ["AGENT", "L1_MGR", "L2_MGR", "EXEC"] },
    { id: "agent", label: "Field Agent PWA", icon: Smartphone, roles: ["AGENT", "L1_MGR", "L2_MGR"] },
    { id: "selfcure", label: "Self-Cure & Payments", icon: Send, roles: ["L1_MGR", "L2_MGR", "EXEC"] },
  ];

  const visibleTabs = currentUser
    ? tabs.filter((t) => t.roles.includes(currentUser.role))
    : tabs;

  const activeTabObj = tabs.find((t) => t.id === tab) || tabs[0];

  return (
    <div className="flex min-h-screen bg-[#FAF8F5] text-stone-900">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Dark Slate/Navy Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-60 flex-col bg-[#0F172A] text-slate-200 transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-600 text-sm font-black text-white">
              RQ
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-white">Recover-IQ</h1>
              <p className="text-[10px] text-slate-400">Field &amp; Self-Cure</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {visibleTabs.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => {
                  setTab(t.id);
                  setSidebarOpen(false);
                }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition ${
                  active
                    ? "bg-slate-800 text-white"
                    : "text-slate-300 hover:bg-slate-800/60 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {t.label}
              </button>
            );
          })}
        </nav>

        {currentUser && (
          <div className="border-t border-slate-800 p-3 text-[11px] text-slate-400">
            <div className="flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              <span>
                RBAC: <strong className="text-slate-200">{currentUser.role}</strong>
              </span>
            </div>
          </div>
        )}
      </aside>

      {/* Right Main Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-stone-200 bg-white/95 backdrop-blur">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                className="rounded-lg border border-stone-200 bg-stone-50 p-1.5 text-stone-700 hover:bg-stone-100 lg:hidden"
                aria-label="Open sidebar"
              >
                <Menu className="h-4 w-4" />
              </button>
              <h2 className="text-sm font-semibold text-stone-900">{activeTabObj.label}</h2>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SyncPill isOffline={isOfflineSimulated} pendingCount={0} />
              {isAuthenticated ? (
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100 hover:text-stone-900"
                >
                  <LogOut className="h-3.5 w-3.5 text-rose-600" /> Sign Out
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    setLoginError(null);
                    setAuthModalOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-100"
                >
                  <LogIn className="h-3.5 w-3.5 text-amber-700" /> Sign In
                </button>
              )}
              {currentUser && (
                <div className="flex items-center gap-2 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1">
                  <UserCheck className="h-3.5 w-3.5 text-amber-700" />
                  <select
                    aria-label="Active RBAC Role"
                    value={currentUser.id}
                    onChange={(e) => handleUserChange(e.target.value)}
                    className="bg-transparent text-xs font-medium text-stone-900 outline-none"
                  >
                    {users.map((u) => (
                      <option key={u.id} value={u.id} className="bg-white text-stone-900">
                        [{u.role}] {u.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <button
                onClick={refreshCases}
                className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-2.5 py-1.5 text-xs text-stone-700 hover:bg-stone-100 hover:text-stone-900"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </button>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-4">
        {apiError && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
            {apiError}
          </div>
        )}

        {currentUser ? (
          <>
            {tab === "dashboard" && (
              <CommandDashboardView user={currentUser} refreshTick={refreshTick} />
            )}
            {tab === "intake" && (
              <IntakeRoutingView
                user={currentUser}
                cases={cases}
                agents={agents}
                onOpenCase={setSelectedCaseId}
                onRefresh={refreshCases}
              />
            )}
            {tab === "agent" && (
              <AgentPwaView
                user={currentUser}
                agents={agents}
                isOfflineSimulated={isOfflineSimulated}
                onToggleOfflineSim={() => setIsOfflineSimulated((v) => !v)}
                onOpenCase={setSelectedCaseId}
                onDataChanged={refreshCases}
              />
            )}
            {tab === "selfcure" && (
              <SelfCurePaymentsView
                user={currentUser}
                cases={cases}
                onRefreshAll={refreshCases}
              />
            )}
          </>
        ) : (
          <div className="rounded-2xl border border-stone-200 bg-white p-8 text-center text-sm text-stone-600">
            Connecting to Recover-IQ API...
          </div>
        )}
      </main>

      <CaseDetailModal
        caseId={selectedCaseId}
        user={
          currentUser || {
            id: "usr-exec",
            username: "ananya.rao",
            name: "Ananya Rao",
            role: "EXEC",
            pincodes: [],
            dpd_buckets: [],
            performance_score: 98,
            active: true,
          }
        }
        onClose={() => setSelectedCaseId(null)}
      />

      {authModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-sm rounded-xl border border-stone-200 bg-white p-5 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <LogIn className="h-4 w-4 text-amber-700" />
                <h3 className="text-sm font-semibold text-stone-900">Sign In to Recover-IQ</h3>
              </div>
              <button
                type="button"
                onClick={() => setAuthModalOpen(false)}
                className="rounded p-1 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
                aria-label="Close sign in modal"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleLoginSubmit} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">
                  Username or Email
                </label>
                <input
                  type="text"
                  required
                  value={loginUsername}
                  onChange={(e) => setLoginUsername(e.target.value)}
                  placeholder="l1_mgr@recoveriq.local"
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-xs text-stone-900 outline-none focus:border-amber-600"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-stone-700">
                  Password
                </label>
                <input
                  type="password"
                  required
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-stone-300 px-3 py-2 text-xs text-stone-900 outline-none focus:border-amber-600"
                />
              </div>

              {loginError && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {loginError}
                </div>
              )}

              <div className="flex items-center justify-between pt-1">
                <button
                  type="button"
                  onClick={fillDemoCredentials}
                  className="text-xs font-medium text-amber-700 hover:text-amber-800 hover:underline"
                >
                  Fill Demo Credentials
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setAuthModalOpen(false)}
                    className="rounded-lg border border-stone-200 px-3 py-1.5 text-xs text-stone-600 hover:bg-stone-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={loginBusy}
                    className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
                  >
                    {loginBusy ? "Signing in..." : "Sign In"}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
      </div>
    </div>
  );
}
