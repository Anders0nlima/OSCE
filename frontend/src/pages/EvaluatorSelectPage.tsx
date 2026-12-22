import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  CloudOff,
  DownloadCloud,
  RefreshCw,
  Smartphone,
  Wifi,
  WifiOff,
} from "lucide-react";
import { ApiError, evaluatorApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import { bundleKey, osceDb } from "../db/osceDb";
import { countPendingEvaluations, syncPendingEvaluations } from "../services/syncService";
import type { EvaluatorExamBrief } from "../types/osce";

export function EvaluatorSelectPage() {
  const navigate = useNavigate();
  const [exams, setExams] = useState<EvaluatorExamBrief[]>([]);
  const [cachedKeys, setCachedKeys] = useState<Set<string>>(new Set());
  const [pendingCount, setPendingCount] = useState(0);
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [loading, setLoading] = useState(true);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    setLoading(true);
    setError(null);

    const bundles = await osceDb.bundles.toArray();
    setCachedKeys(new Set(bundles.map((b) => b.key)));
    setPendingCount(await countPendingEvaluations());

    if (navigator.onLine) {
      try {
        const openExams = await evaluatorApi.listOpenExams();
        setExams(openExams);
        setLoading(false);
        return;
      } catch (err) {
        if (bundles.length === 0) {
          setError(
            err instanceof ApiError
              ? err.message
              : "Não foi possível carregar as provas abertas."
          );
        }
      }
    }

    // Fallback offline a partir dos pacotes ja salvos no IndexedDB
    const examMap = new Map<number, EvaluatorExamBrief>();
    for (const row of bundles) {
      const existing = examMap.get(row.exam_id);
      const stBrief = {
        id: row.bundle.station.id,
        station_number: row.bundle.station.station_number,
        title: row.bundle.station.title,
        scenario: row.bundle.station.scenario,
        clinical_case: row.bundle.station.clinical_case,
        max_score: row.bundle.station.max_score,
        is_assigned_to_me:
          row.bundle.exam.assigned_station_number === row.bundle.station.station_number,
      };
      if (!existing) {
        examMap.set(row.exam_id, { ...row.bundle.exam, stations: [stBrief] });
      } else {
        existing.stations.push(stBrief);
      }
    }
    setExams(Array.from(examMap.values()));
    setLoading(false);
  }, []);

  useEffect(() => {
    loadState();

    const handleOnline = async () => {
      setIsOnline(true);
      await syncPendingEvaluations();
      await loadState();
    };
    const handleOffline = () => setIsOnline(false);

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [loadState]);

  const handleOpenStation = async (examId: number, stationId: number) => {
    const key = bundleKey(examId, stationId);
    setError(null);

    if (navigator.onLine) {
      setDownloadingKey(key);
      try {
        const bundle = await evaluatorApi.getStationBundle(examId, stationId);
        await osceDb.bundles.put({
          key,
          exam_id: examId,
          station_id: stationId,
          downloaded_at: new Date().toISOString(),
          bundle,
        });
        navigate(`/avaliar/${examId}/estacao/${stationId}`);
        return;
      } catch (err) {
        const cached = await osceDb.bundles.get(key);
        if (cached) {
          navigate(`/avaliar/${examId}/estacao/${stationId}`);
          return;
        }
        setError(
          err instanceof ApiError
            ? err.message
            : "Erro ao sincronizar estação para uso offline."
        );
      } finally {
        setDownloadingKey(null);
      }
    } else {
      const cached = await osceDb.bundles.get(key);
      if (cached) {
        navigate(`/avaliar/${examId}/estacao/${stationId}`);
      } else {
        setError("Sem internet e esta estação ainda não foi baixada para este celular.");
      }
    }
  };

  const handleManualSync = async () => {
    setSyncing(true);
    await syncPendingEvaluations();
    setPendingCount(await countPendingEvaluations());
    setSyncing(false);
  };

  return (
    <AppLayout>
      <div className="mx-auto max-w-3xl space-y-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-teal-50 p-2.5 text-teal-700">
                <Smartphone className="h-6 w-6" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-slate-900">Aplicação em Sala (Avaliador)</h1>
                <p className="text-xs text-slate-600">
                  Selecione o OSCE aberto e sua estação para baixar a turma e trabalhar offline.
                </p>
              </div>
            </div>

            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                isOnline ? "bg-emerald-50 text-emerald-700" : "bg-amber-100 text-amber-800"
              }`}
            >
              {isOnline ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
              {isOnline ? "Online" : "Sem conexão (Modo Offline)"}
            </span>
          </div>

          {pendingCount > 0 && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <CloudOff className="h-4 w-4" />
                {pendingCount} avaliação(ões) pendente(s) de envio no celular
              </span>
              {isOnline && (
                <button
                  type="button"
                  disabled={syncing}
                  onClick={handleManualSync}
                  className="inline-flex items-center gap-1 rounded-lg bg-amber-700 px-3 py-1 font-semibold text-white hover:bg-amber-800 disabled:opacity-60"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
                  {syncing ? "Enviando..." : "Sincronizar agora"}
                </button>
              )}
            </div>
          )}
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Carregando avaliações abertas...
          </div>
        ) : exams.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center">
            <p className="text-sm font-semibold text-slate-800">
              Nenhuma avaliação aberta encontrada
            </p>
            <p className="mt-1 text-xs text-slate-500">
              O coordenador precisa clicar em &quot;Abrir Prova&quot; na esteira antes da aplicação.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {exams.map((exam) => (
              <div
                key={exam.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-xs font-semibold uppercase text-teal-700">
                      {exam.discipline} · {exam.academic_term} · {exam.station_duration_minutes} min
                    </span>
                    <h2 className="text-lg font-bold text-slate-900">{exam.title}</h2>
                  </div>
                </div>

                <div className="grid gap-2.5 sm:grid-cols-2">
                  {exam.stations.map((st) => {
                    const key = bundleKey(exam.id, st.id);
                    const isCached = cachedKeys.has(key);
                    const isDownloading = downloadingKey === key;

                    return (
                      <button
                        key={st.id}
                        type="button"
                        disabled={isDownloading}
                        onClick={() => handleOpenStation(exam.id, st.id)}
                        className={`flex items-center justify-between gap-3 rounded-xl border p-3.5 text-left transition ${
                          st.is_assigned_to_me
                            ? "border-teal-600 bg-teal-50/70 hover:bg-teal-50"
                            : "border-slate-200 bg-slate-50/60 hover:bg-slate-100"
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-xs font-bold text-teal-800">
                              Estação {st.station_number}
                            </span>
                            {st.is_assigned_to_me && (
                              <span className="rounded-full bg-teal-700 px-2 py-0.5 text-[10px] font-semibold text-white">
                                Sua sala
                              </span>
                            )}
                          </div>
                          <p className="truncate text-sm font-semibold text-slate-900">{st.title}</p>
                          <p className="text-[11px] text-slate-500">
                            Máx {st.max_score.toFixed(2)} pts
                            {st.scenario ? ` · ${st.scenario}` : ""}
                          </p>
                        </div>

                        <div className="shrink-0">
                          {isDownloading ? (
                            <RefreshCw className="h-5 w-5 animate-spin text-teal-700" />
                          ) : isCached ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                              <CheckCircle2 className="h-3 w-3" />
                              Offline OK
                            </span>
                          ) : (
                            <DownloadCloud className="h-5 w-5 text-slate-400" />
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppLayout>
  );
}
