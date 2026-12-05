"use client";

import { Wifi, WifiOff, RefreshCw, CheckCircle2 } from "lucide-react";

export interface SyncPillProps {
  isOffline: boolean;
  pendingCount: number;
  isSyncing?: boolean;
  onSyncClick?: () => void;
}

/**
 * Persistent sync & connectivity status pill (Nielsen #1: Visibility of system status).
 */
export function SyncPill({
  isOffline,
  pendingCount,
  isSyncing = false,
  onSyncClick,
}: SyncPillProps) {
  if (isSyncing) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-500/40 bg-sky-500/15 px-3 py-1 text-xs font-medium text-sky-300">
        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
        Syncing…
      </span>
    );
  }

  if (isOffline) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-3 py-1 text-xs font-medium text-amber-300">
        <WifiOff className="h-3.5 w-3.5" />
        Offline{pendingCount > 0 ? ` · ${pendingCount} pending` : ""}
      </span>
    );
  }

  if (pendingCount > 0) {
    return (
      <button
        type="button"
        onClick={onSyncClick}
        className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-3 py-1 text-xs font-medium text-amber-300 transition hover:bg-amber-500/25"
        title="Click to sync pending offline events"
      >
        <Wifi className="h-3.5 w-3.5" />
        Online · {pendingCount} pending
      </button>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300">
      <CheckCircle2 className="h-3.5 w-3.5" />
      All synced
    </span>
  );
}
