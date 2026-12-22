import Dexie, { type EntityTable } from "dexie";
import type { StationOfflineBundle } from "../types/osce";

export interface CachedBundleRow {
  key: string; // `${examId}:${stationId}`
  exam_id: number;
  station_id: number;
  downloaded_at: string;
  bundle: StationOfflineBundle;
}

export type LocalSyncStatus = "PENDING" | "SYNCED" | "CONFLICT" | "ERROR";

export interface QueuedEvaluationRow {
  client_uuid: string;
  exam_id: number;
  station_id: number;
  student_id: number;
  student_name: string;
  answers: Record<string, string>;
  client_score: number;
  student_feedback: string;
  internal_note: string;
  evaluated_at: string;
  sync_status: LocalSyncStatus;
  error_message?: string;
}

class OsceOfflineDatabase extends Dexie {
  bundles!: EntityTable<CachedBundleRow, "key">;
  syncQueue!: EntityTable<QueuedEvaluationRow, "client_uuid">;

  constructor() {
    super("osce_famed_offline_db");
    this.version(1).stores({
      bundles: "key, exam_id, station_id, downloaded_at",
      syncQueue: "client_uuid, [exam_id+station_id], student_id, sync_status, evaluated_at",
    });
  }
}

export const osceDb = new OsceOfflineDatabase();

export function bundleKey(examId: number, stationId: number): string {
  return `${examId}:${stationId}`;
}
