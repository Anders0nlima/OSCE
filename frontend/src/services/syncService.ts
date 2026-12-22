import { evaluatorApi } from "../api/client";
import { bundleKey, osceDb, type QueuedEvaluationRow } from "../db/osceDb";

let syncInFlight: Promise<number> | null = null;

export async function enqueueEvaluation(row: QueuedEvaluationRow): Promise<void> {
  await osceDb.syncQueue.put(row);
}

export async function countPendingEvaluations(
  examId?: number,
  stationId?: number
): Promise<number> {
  const allPending = await osceDb.syncQueue.where("sync_status").equals("PENDING").toArray();
  if (examId !== undefined && stationId !== undefined) {
    return allPending.filter((r) => r.exam_id === examId && r.station_id === stationId).length;
  }
  return allPending.length;
}

export async function syncPendingEvaluations(): Promise<number> {
  if (!navigator.onLine) return 0;
  if (syncInFlight) return syncInFlight;

  syncInFlight = (async () => {
    const pending = await osceDb.syncQueue
      .where("sync_status")
      .equals("PENDING")
      .toArray();
    if (pending.length === 0) return 0;

    try {
      const response = await evaluatorApi.syncBatch(
        pending.map((row) => ({
          client_uuid: row.client_uuid,
          exam_id: row.exam_id,
          station_id: row.station_id,
          student_id: row.student_id,
          answers: row.answers,
          student_feedback: row.student_feedback || null,
          internal_note: row.internal_note || null,
          evaluated_at: row.evaluated_at,
        }))
      );

      let syncedCount = 0;
      for (const res of response.results) {
        const localRow = pending.find((p) => p.client_uuid === res.client_uuid);
        if (!localRow) continue;

        if (res.status === "synced" || res.status === "already_synced") {
          syncedCount += 1;
          await osceDb.syncQueue.update(res.client_uuid, {
            sync_status: "SYNCED",
            error_message: undefined,
          });

          // Atualiza o bundle em cache local para manter already_evaluated consistente
          const key = bundleKey(localRow.exam_id, localRow.station_id);
          const cached = await osceDb.bundles.get(key);
          if (cached) {
            const exists = cached.bundle.already_evaluated.some(
              (ev) => ev.student_id === localRow.student_id
            );
            if (!exists) {
              cached.bundle.already_evaluated.push({
                student_id: localRow.student_id,
                evaluator_id: 0,
                evaluator_name: "Você",
                final_score: res.final_score ?? localRow.client_score,
                evaluated_at: localRow.evaluated_at,
                client_uuid: localRow.client_uuid,
              });
              await osceDb.bundles.put(cached);
            }
          }
        } else if (res.status === "conflict") {
          await osceDb.syncQueue.update(res.client_uuid, {
            sync_status: "CONFLICT",
            error_message: res.detail || "Estudante já avaliado nesta estação.",
          });
        } else {
          await osceDb.syncQueue.update(res.client_uuid, {
            sync_status: "ERROR",
            error_message: res.detail || "Erro ao sincronizar registro.",
          });
        }
      }
      return syncedCount;
    } catch {
      // Rede instavel ou timeout: mantem itens como PENDING para proxima tentativa
      return 0;
    } finally {
      syncInFlight = null;
    }
  })();

  return syncInFlight;
}
