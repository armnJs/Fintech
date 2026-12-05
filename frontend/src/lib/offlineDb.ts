import Dexie, { type Table } from "dexie";
import type { CaseSummary } from "./types";

export interface QueuedOfflineEvent {
  id?: number;
  client_event_uuid: string;
  kind: "CHECK_IN" | "PTP";
  label: string;
  payload: Record<string, unknown>;
  created_at: string;
}

class RecoverIQOfflineDB extends Dexie {
  cachedCases!: Table<CaseSummary, string>;
  queuedEvents!: Table<QueuedOfflineEvent, number>;

  constructor() {
    super("recover_iq_offline_db");
    this.version(1).stores({
      cachedCases: "id, account_no, assigned_agent_id, risk_score",
      queuedEvents: "++id, client_event_uuid, kind, created_at",
    });
  }
}

export const offlineDb = new RecoverIQOfflineDB();

export async function cacheWorklistCases(cases: CaseSummary[]) {
  await offlineDb.cachedCases.clear();
  if (cases.length > 0) {
    await offlineDb.cachedCases.bulkPut(cases);
  }
}

export async function getCachedWorklistCases(): Promise<CaseSummary[]> {
  const rows = await offlineDb.cachedCases.toArray();
  return rows.sort((a, b) => b.risk_score - a.risk_score || b.dpd - a.dpd);
}

export async function enqueueOfflineEvent(
  kind: "CHECK_IN" | "PTP",
  label: string,
  payload: Record<string, unknown>
) {
  const item: QueuedOfflineEvent = {
    client_event_uuid: String(payload.client_event_uuid || crypto.randomUUID()),
    kind,
    label,
    payload,
    created_at: new Date().toISOString(),
  };
  await offlineDb.queuedEvents.add(item);
  return item;
}
