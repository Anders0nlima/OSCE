import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Clock,
  CloudOff,
  FileText,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { evaluatorApi, stationsApi } from "../api/client";
import { bundleKey, osceDb, type QueuedEvaluationRow } from "../db/osceDb";
import { enqueueEvaluation, syncPendingEvaluations } from "../services/syncService";
import type { BundleStudentItem, ChecklistItem, StationOfflineBundle } from "../types/osce";
import { computeClientStationScore } from "../utils/scoring";

function makeClientUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `eval-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function formatTimer(seconds: number): string {
  const mins = Math.floor(Math.abs(seconds) / 60);
  const secs = Math.abs(seconds) % 60;
  const sign = seconds < 0 ? "-" : "";
  return `${sign}${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function EvaluatorStationPage() {
  const { examId: examIdStr, stationId: stationIdStr } = useParams<{
    examId: string;
    stationId: string;
  }>();
  const examId = Number(examIdStr);
  const stationId = Number(stationIdStr);

  const [bundle, setBundle] = useState<StationOfflineBundle | null>(null);
  const [queueRows, setQueueRows] = useState<QueuedEvaluationRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [syncing, setSyncing] = useState(false);

  // Busca de alunos
  const [searchQuery, setSearchQuery] = useState("");
  const [duplicateAlert, setDuplicateAlert] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [showStationGuide, setShowStationGuide] = useState(false);

  // Avaliacao ativa de um aluno
  const [activeStudent, setActiveStudent] = useState<BundleStudentItem | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [studentFeedback, setStudentFeedback] = useState("");
  const [internalNote, setInternalNote] = useState("");
  const [blankWarning, setBlankWarning] = useState(false);

  // Cronometro opcional da estacao
  const [secondsLeft, setSecondsLeft] = useState(600);
  const [timerRunning, setTimerRunning] = useState(false);

  const blockRefs = useRef<Record<number, HTMLDivElement | null>>({});

  const refreshQueue = useCallback(async () => {
    const rows = await osceDb.syncQueue
      .where("[exam_id+station_id]")
      .equals([examId, stationId])
      .toArray();
    setQueueRows(rows);
  }, [examId, stationId]);

  const loadBundle = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    const key = bundleKey(examId, stationId);
    const cached = await osceDb.bundles.get(key);
    if (cached) {
      setBundle(cached.bundle);
      setSecondsLeft(cached.bundle.exam.station_duration_minutes * 60);
      setLoading(false);
    }

    if (navigator.onLine) {
      try {
        const fresh = await evaluatorApi.getStationBundle(examId, stationId);
        await osceDb.bundles.put({
          key,
          exam_id: examId,
          station_id: stationId,
          downloaded_at: new Date().toISOString(),
          bundle: fresh,
        });
        setBundle(fresh);
        if (!cached) {
          setSecondsLeft(fresh.exam.station_duration_minutes * 60);
        }
      } catch {
        if (!cached) {
          setLoadError("Não foi possível baixar os dados da estação.");
        }
      }
    } else if (!cached) {
      setLoadError("Você está offline e esta estação ainda não foi baixada.");
    }

    await refreshQueue();
    setLoading(false);
  }, [examId, stationId, refreshQueue]);

  useEffect(() => {
    loadBundle();
  }, [loadBundle]);

  // Listeners de rede + sync periodico
  useEffect(() => {
    const runSync = async () => {
      if (!navigator.onLine) return;
      setSyncing(true);
      await syncPendingEvaluations();
      await refreshQueue();
      setSyncing(false);
    };

    const handleOnline = () => {
      setIsOnline(true);
      runSync();
    };
    const handleOffline = () => setIsOnline(false);

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    const interval = window.setInterval(runSync, 15000);

    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      window.clearInterval(interval);
    };
  }, [refreshQueue]);

  // Cronometro
  useEffect(() => {
    if (!timerRunning) return;
    const id = window.setInterval(() => {
      setSecondsLeft((prev) => prev - 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [timerRunning]);

  const pendingRows = queueRows.filter((r) => r.sync_status === "PENDING");
  const conflictRows = queueRows.filter((r) => r.sync_status === "CONFLICT");

  // Protecao contra fechamento da aba com avaliacoes ainda nao enviadas
  useEffect(() => {
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      if (pendingRows.length > 0) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [pendingRows.length]);

  const evaluatedMap = useMemo(() => {
    const map = new Map<number, { score: number; label: string }>();
    if (bundle) {
      for (const rec of bundle.already_evaluated) {
        map.set(rec.student_id, {
          score: rec.final_score,
          label: `Avaliado por ${rec.evaluator_name}`,
        });
      }
    }
    for (const q of queueRows) {
      if (q.sync_status === "CONFLICT") continue;
      map.set(q.student_id, {
        score: q.client_score,
        label: q.sync_status === "PENDING" ? "Salvo offline (aguardando envio)" : "Sincronizado",
      });
    }
    return map;
  }, [bundle, queueRows]);

  const { pendingStudents, evaluatedStudents } = useMemo(() => {
    if (!bundle) return { pendingStudents: [], evaluatedStudents: [] };
    const q = searchQuery.trim().toLowerCase();
    const filtered = bundle.students.filter((s) => {
      if (!q) return true;
      return (
        s.name.toLowerCase().includes(q) ||
        (s.registration_number || "").toLowerCase().includes(q) ||
        s.email.toLowerCase().includes(q)
      );
    });

    const pending: BundleStudentItem[] = [];
    const done: BundleStudentItem[] = [];
    for (const st of filtered) {
      if (evaluatedMap.has(st.id)) {
        done.push(st);
      } else {
        pending.push(st);
      }
    }
    return { pendingStudents: pending, evaluatedStudents: done };
  }, [bundle, searchQuery, evaluatedMap]);

  const allItems: ChecklistItem[] = useMemo(() => {
    if (!bundle) return [];
    return bundle.station.checklist_blocks.flatMap((b) =>
      b.items.filter((i) => !i.is_annulled)
    );
  }, [bundle]);

  const blankItemsCount = useMemo(
    () => allItems.filter((item) => !answers[String(item.id)]).length,
    [allItems, answers]
  );

  const liveScore = useMemo(() => {
    if (!bundle) return { rawScore: 0, finalScore: 0, eliminated: false };
    return computeClientStationScore(
      bundle.station.checklist_blocks,
      answers,
      bundle.exam.floor_at_zero
    );
  }, [bundle, answers]);

  const startEvaluationForStudent = (student: BundleStudentItem) => {
    setDuplicateAlert(null);
    if (evaluatedMap.has(student.id)) {
      const info = evaluatedMap.get(student.id)!;
      setDuplicateAlert(
        `${student.name} já foi avaliado nesta estação (${info.score.toFixed(2)} pts — ${info.label}). Não é possível duplicar a ficha.`
      );
      return;
    }
    setActiveStudent(student);
    setAnswers({});
    setStudentFeedback("");
    setInternalNote("");
    setBlankWarning(false);
    if (bundle) {
      setSecondsLeft(bundle.exam.station_duration_minutes * 60);
      setTimerRunning(false);
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const selectOption = (itemId: number, optionId: string) => {
    setBlankWarning(false);
    setAnswers((prev) => ({
      ...prev,
      [String(itemId)]: optionId,
    }));
  };

  const fillBlanksAsUnsatisfactory = () => {
    const next = { ...answers };
    for (const item of allItems) {
      const key = String(item.id);
      if (next[key]) continue;
      // Escolhe a opcao de menor pontuacao (em empate, a ultima da lista)
      let lowestOpt = item.options[item.options.length - 1];
      for (const opt of item.options) {
        if (opt.points <= lowestOpt.points) {
          lowestOpt = opt;
        }
      }
      if (lowestOpt) {
        next[key] = lowestOpt.id;
      }
    }
    setAnswers(next);
    setBlankWarning(false);
  };

  const finalizeEvaluation = async (ignoreBlanks = false) => {
    if (!bundle || !activeStudent) return;

    if (!ignoreBlanks && blankItemsCount > 0) {
      setBlankWarning(true);
      return;
    }

    const row: QueuedEvaluationRow = {
      client_uuid: makeClientUuid(),
      exam_id: examId,
      station_id: stationId,
      student_id: activeStudent.id,
      student_name: activeStudent.name,
      answers: { ...answers },
      client_score: liveScore.finalScore,
      student_feedback: studentFeedback.trim(),
      internal_note: internalNote.trim(),
      evaluated_at: new Date().toISOString(),
      sync_status: "PENDING",
    };

    await enqueueEvaluation(row);
    await refreshQueue();

    const finishedName = activeStudent.name;
    setActiveStudent(null);
    setSearchQuery("");
    setTimerRunning(false);
    setToastMsg(`Avaliação de ${finishedName} salva (${liveScore.finalScore.toFixed(2)} pts).`);
    window.setTimeout(() => setToastMsg(null), 4000);

    if (navigator.onLine) {
      setSyncing(true);
      await syncPendingEvaluations();
      await refreshQueue();
      setSyncing(false);
    }
  };

  const handleManualSync = async () => {
    setSyncing(true);
    await syncPendingEvaluations();
    await refreshQueue();
    setSyncing(false);
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 text-sm text-slate-600">
        Sincronizando estação e turma para uso offline...
      </div>
    );
  }

  if (loadError || !bundle) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
          <p className="text-sm font-semibold text-red-700">
            {loadError || "Estação não disponível."}
          </p>
          <Link
            to="/avaliar"
            className="mt-4 inline-block rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white"
          >
            Voltar para seleção de provas
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 pb-16">
      {/* Barra superior de status offline/sync */}
      <div className="sticky top-0 z-30 border-b border-slate-200 bg-white shadow-sm">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-2 px-3 py-2">
          <div className="flex items-center gap-2">
            {activeStudent ? (
              <button
                type="button"
                onClick={() => {
                  if (
                    Object.keys(answers).length === 0 ||
                    window.confirm("Descartar esta avaliação não finalizada?")
                  ) {
                    setActiveStudent(null);
                    setTimerRunning(false);
                  }
                }}
                className="rounded-lg border border-slate-200 p-1.5 text-slate-700 hover:bg-slate-100"
              >
                <ArrowLeft className="h-4 w-4" />
              </button>
            ) : (
              <Link
                to="/avaliar"
                className="rounded-lg border border-slate-200 p-1.5 text-slate-700 hover:bg-slate-100"
              >
                <ArrowLeft className="h-4 w-4" />
              </Link>
            )}
            <div>
              <p className="text-xs font-bold text-teal-800">
                Estação {bundle.station.station_number} · {bundle.exam.discipline}
              </p>
              <p className="max-w-[180px] truncate text-xs font-medium text-slate-600 sm:max-w-xs">
                {bundle.station.title}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setShowStationGuide(true)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
            >
              <BookOpen className="h-3.5 w-3.5 text-teal-700" />
              Roteiro
            </button>

            <span
              className={`inline-flex items-center gap-1 rounded-full px-2 py-1 text-[11px] font-semibold ${
                isOnline ? "bg-emerald-50 text-emerald-700" : "bg-amber-100 text-amber-800"
              }`}
              title="Pronto — modo offline ativo"
            >
              {isOnline ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
              <span className="hidden sm:inline">{isOnline ? "Offline ativo" : "Sem rede"}</span>
            </span>
          </div>
        </div>

        {/* Selo discreto de fila de envio / sincronizacao */}
        <div className="border-t border-slate-100 bg-slate-50 px-3 py-1">
          <div className="mx-auto flex max-w-2xl items-center justify-between text-[11px]">
            <span className="inline-flex items-center gap-1 text-teal-800">
              <CheckCircle2 className="h-3 w-3" />
              Pronto — modo offline ativo ({bundle.students.length} estudantes em cache)
            </span>

            {pendingRows.length > 0 ? (
              <button
                type="button"
                onClick={handleManualSync}
                disabled={!isOnline || syncing}
                className="inline-flex items-center gap-1 font-semibold text-amber-700 hover:underline disabled:opacity-70"
              >
                {syncing ? (
                  <RefreshCw className="h-3 w-3 animate-spin" />
                ) : (
                  <CloudOff className="h-3 w-3" />
                )}
                {pendingRows.length} pendente(s) de envio
              </button>
            ) : (
              <span className="text-slate-500">Tudo sincronizado</span>
            )}
          </div>
        </div>

        {/* Cabecalho fixo quando ha estudante em avaliacao */}
        {activeStudent && (
          <div className="border-t border-teal-200 bg-teal-900 px-3 py-2.5 text-white">
            <div className="mx-auto flex max-w-2xl flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate text-sm font-bold">{activeStudent.name}</p>
                <p className="text-[11px] text-teal-100">
                  {activeStudent.registration_number
                    ? `Matrícula: ${activeStudent.registration_number}`
                    : activeStudent.email}{" "}
                  · Estação {bundle.station.station_number}
                </p>
              </div>

              <div className="flex items-center gap-3">
                {/* Cronometro opcional */}
                <div
                  className={`flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-bold ${
                    secondsLeft <= 0
                      ? "bg-red-600 text-white"
                      : secondsLeft <= 60
                        ? "bg-amber-400 text-slate-900"
                        : "bg-teal-800 text-teal-50"
                  }`}
                >
                  <Clock className="h-3.5 w-3.5" />
                  <span>{formatTimer(secondsLeft)}</span>
                  <button
                    type="button"
                    onClick={() => setTimerRunning((r) => !r)}
                    className="ml-1 rounded p-0.5 hover:bg-black/15"
                    title={timerRunning ? "Pausar" : "Iniciar"}
                  >
                    {timerRunning ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setTimerRunning(false);
                      setSecondsLeft(bundle.exam.station_duration_minutes * 60);
                    }}
                    className="rounded p-0.5 hover:bg-black/15"
                    title="Zerar cronômetro"
                  >
                    <RotateCcw className="h-3 w-3" />
                  </button>
                </div>

                {/* Nota ao vivo */}
                <div className="text-right">
                  <p className="text-[10px] uppercase text-teal-200">Nota parcial</p>
                  <p className="text-base font-extrabold leading-tight">
                    {liveScore.eliminated ? (
                      <span className="text-red-300">0,00 (ZERADA)</span>
                    ) : (
                      `${liveScore.finalScore.toFixed(2)} / ${bundle.station.max_score.toFixed(2)}`
                    )}
                  </p>
                </div>
              </div>
            </div>

            {/* Barrinha horizontal de atalhos dos blocos */}
            <div className="mx-auto mt-2 flex max-w-2xl gap-1.5 overflow-x-auto pb-0.5">
              {bundle.station.checklist_blocks.map((blk) => (
                <button
                  key={blk.id}
                  type="button"
                  onClick={() =>
                    blockRefs.current[blk.id]?.scrollIntoView({
                      behavior: "smooth",
                      block: "start",
                    })
                  }
                  className="shrink-0 rounded-full bg-teal-800 px-3 py-1 text-[11px] font-semibold text-teal-50 hover:bg-teal-700"
                >
                  {blk.title}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Conteudo principal */}
      <div className="mx-auto max-w-2xl space-y-4 px-3 pt-4">
        {conflictRows.length > 0 && (
          <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-800">
            <p className="font-bold">Atenção — conflito detectado no envio:</p>
            {conflictRows.map((c) => (
              <p key={c.client_uuid} className="mt-1">
                • {c.student_name}: {c.error_message}
              </p>
            ))}
          </div>
        )}

        {toastMsg && (
          <div className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-800 shadow-sm">
            {toastMsg}
          </div>
        )}

        {!activeStudent ? (
          /* TELA 1: BUSCA INSTANTANEA OFFLINE DO ALUNO */
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Identificar estudante (busca instantânea offline)
              </label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Digite nome ou matrícula..."
                  className="w-full rounded-xl border border-slate-300 py-3 pl-10 pr-9 text-base outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                  >
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>

              {duplicateAlert && (
                <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs font-medium text-amber-900">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                  <span>{duplicateAlert}</span>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <p className="px-1 text-xs font-bold uppercase tracking-wide text-slate-600">
                Pendentes nesta estação ({pendingStudents.length})
              </p>
              {pendingStudents.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
                  Nenhum estudante pendente para este filtro.
                </div>
              ) : (
                pendingStudents.map((st) => (
                  <button
                    key={st.id}
                    type="button"
                    onClick={() => startEvaluationForStudent(st)}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3.5 text-left shadow-sm transition active:scale-[0.99] hover:border-teal-500"
                  >
                    <div>
                      <p className="text-base font-semibold text-slate-900">{st.name}</p>
                      <p className="text-xs text-slate-500">
                        {st.registration_number ? `Matrícula: ${st.registration_number}` : st.email}
                      </p>
                    </div>
                    <span className="rounded-lg bg-teal-50 px-3 py-1.5 text-xs font-bold text-teal-800">
                      Avaliar
                    </span>
                  </button>
                ))
              )}
            </div>

            {evaluatedStudents.length > 0 && (
              <div className="space-y-2 pt-2">
                <p className="px-1 text-xs font-bold uppercase tracking-wide text-slate-500">
                  Já avaliados ({evaluatedStudents.length})
                </p>
                {evaluatedStudents.map((st) => {
                  const info = evaluatedMap.get(st.id)!;
                  return (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => startEvaluationForStudent(st)}
                      className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-left opacity-80"
                    >
                      <div>
                        <p className="text-sm font-semibold text-slate-700">{st.name}</p>
                        <p className="text-[11px] text-slate-500">{info.label}</p>
                      </div>
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-800">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {info.score.toFixed(2)}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ) : (
          /* TELA 2: CHECKLIST POR TOQUES */
          <div className="space-y-4">
            {bundle.station.checklist_blocks.map((block) => (
              <div
                key={block.id}
                ref={(el) => {
                  blockRefs.current[block.id] = el;
                }}
                className="scroll-mt-44 space-y-2.5"
              >
                <div className="flex items-center justify-between px-1">
                  <h2 className="text-sm font-bold uppercase tracking-wide text-slate-700">
                    {block.title}
                  </h2>
                  {block.max_score !== null && (
                    <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                      Teto: {block.max_score.toFixed(2)}
                    </span>
                  )}
                </div>

                {block.items
                  .filter((i) => !i.is_annulled)
                  .map((item) => {
                    const selectedId = answers[String(item.id)];
                    const colsClass =
                      item.options.length === 2
                        ? "grid-cols-2"
                        : item.options.length === 3
                          ? "grid-cols-3"
                          : "grid-cols-2";

                    return (
                      <div
                        key={item.id}
                        className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm"
                      >
                        <div className="mb-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            {item.evaluated_by_actor && (
                              <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
                                Paciente-ator
                              </span>
                            )}
                            {item.eliminatory_option_id && (
                              <span className="rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold text-red-700">
                                Item eliminatório
                              </span>
                            )}
                          </div>
                          <p className="mt-1 text-sm font-semibold leading-snug text-slate-900">
                            {item.prompt}
                          </p>
                          {item.description && (
                            <p className="mt-0.5 text-xs text-slate-500">{item.description}</p>
                          )}
                        </div>

                        <div className={`grid gap-2 ${colsClass}`}>
                          {item.options.map((opt) => {
                            const active = selectedId === opt.id;
                            const isElim = item.eliminatory_option_id === opt.id;
                            const isPenalty = opt.points < 0;

                            let btnStyle =
                              "border-slate-200 bg-slate-50 text-slate-800 hover:bg-slate-100";
                            if (active) {
                              if (isElim || isPenalty) {
                                btnStyle = "border-red-600 bg-red-600 text-white shadow-sm";
                              } else if (opt.points > 0) {
                                btnStyle = "border-teal-700 bg-teal-700 text-white shadow-sm";
                              } else {
                                btnStyle = "border-slate-700 bg-slate-700 text-white shadow-sm";
                              }
                            }

                            return (
                              <button
                                key={opt.id}
                                type="button"
                                onClick={() => selectOption(item.id, opt.id)}
                                className={`flex flex-col items-center justify-center rounded-xl border px-2 py-3 text-center transition active:scale-[0.98] ${btnStyle}`}
                              >
                                <span className="text-xs font-bold leading-tight">{opt.label}</span>
                                <span
                                  className={`mt-0.5 text-[11px] font-semibold ${
                                    active ? "text-white/90" : "text-slate-500"
                                  }`}
                                >
                                  ({opt.points > 0 ? `+${opt.points}` : opt.points})
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
              </div>
            ))}

            {/* Botao unico para itens em branco */}
            {blankItemsCount > 0 && (
              <button
                type="button"
                onClick={fillBlanksAsUnsatisfactory}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900 shadow-sm hover:bg-amber-100"
              >
                <Sparkles className="h-4 w-4" />
                Marcar {blankItemsCount} item(ns) em branco como Insatisfatório
              </button>
            )}

            {/* Observacoes */}
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs text-slate-500">
                Dica: use o microfone do teclado do celular para ditar observações rapidamente.
              </p>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Observação ao estudante (feedback formativo)
                </label>
                <textarea
                  rows={2}
                  value={studentFeedback}
                  onChange={(e) => setStudentFeedback(e.target.value)}
                  placeholder="Pontos fortes e o que pode melhorar..."
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-sm outline-none focus:border-teal-600"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Nota interna (visível apenas aos professores)
                </label>
                <textarea
                  rows={2}
                  value={internalNote}
                  onChange={(e) => setInternalNote(e.target.value)}
                  placeholder="Anotação reservada para a banca..."
                  className="w-full rounded-xl border border-slate-300 p-2.5 text-sm outline-none focus:border-teal-600"
                />
              </div>
            </div>

            {blankWarning && (
              <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
                <p className="font-semibold">
                  Ainda há {blankItemsCount} item(ns) sem marcação neste checklist.
                </p>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      fillBlanksAsUnsatisfactory();
                    }}
                    className="rounded-lg bg-amber-700 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    Marcar em branco como Insatisfatório
                  </button>
                  <button
                    type="button"
                    onClick={() => finalizeEvaluation(true)}
                    className="rounded-lg border border-amber-700 bg-white px-3 py-1.5 text-xs font-semibold text-amber-900"
                  >
                    Finalizar mesmo assim
                  </button>
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => finalizeEvaluation(false)}
              className="w-full rounded-2xl bg-teal-700 px-5 py-4 text-base font-bold text-white shadow-md transition active:scale-[0.99] hover:bg-teal-800"
            >
              Finalizar Avaliação ({liveScore.finalScore.toFixed(2)} pts)
            </button>
          </div>
        )}
      </div>

      {/* Modal com Roteiro, Comandos e Anexos da Estacao */}
      {showStationGuide && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 sm:items-center sm:p-4">
          <div className="max-h-[85vh] w-full max-w-xl overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl">
            <div className="mb-3 flex items-center justify-between border-b border-slate-200 pb-2">
              <h3 className="text-base font-bold text-slate-900">
                Roteiro e Materiais — Estação {bundle.station.station_number}
              </h3>
              <button
                type="button"
                onClick={() => setShowStationGuide(false)}
                className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-3 text-sm">
              {bundle.station.use_door_command && bundle.station.door_command && (
                <div className="rounded-xl bg-slate-50 p-3">
                  <p className="text-xs font-bold uppercase text-teal-800">Comando de Porta</p>
                  <p className="mt-1 whitespace-pre-wrap text-slate-700">
                    {bundle.station.door_command}
                  </p>
                </div>
              )}
              {bundle.station.use_desk_command && bundle.station.desk_command && (
                <div className="rounded-xl bg-slate-50 p-3">
                  <p className="text-xs font-bold uppercase text-teal-800">Comando de Mesa</p>
                  <p className="mt-1 whitespace-pre-wrap text-slate-700">
                    {bundle.station.desk_command}
                  </p>
                </div>
              )}
              {bundle.station.use_examiner_notes && bundle.station.examiner_notes && (
                <div className="rounded-xl bg-teal-50 p-3">
                  <p className="text-xs font-bold uppercase text-teal-900">
                    Orientações ao Examinador
                  </p>
                  <p className="mt-1 whitespace-pre-wrap text-slate-800">
                    {bundle.station.examiner_notes}
                  </p>
                </div>
              )}
              {bundle.station.use_actor_script && bundle.station.actor_script && (
                <div className="rounded-xl bg-indigo-50 p-3">
                  <p className="text-xs font-bold uppercase text-indigo-900">
                    Roteiro do Paciente-Ator
                  </p>
                  <p className="mt-1 whitespace-pre-wrap text-slate-800">
                    {bundle.station.actor_script}
                  </p>
                </div>
              )}
              {bundle.station.attachments.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-3">
                  <p className="mb-2 text-xs font-bold uppercase text-slate-700">Anexos</p>
                  <div className="space-y-1.5">
                    {bundle.station.attachments.map((att) => (
                      <button
                        key={att.id}
                        type="button"
                        disabled={!isOnline}
                        onClick={() =>
                          stationsApi.openAttachment(bundle.station.id, att.id, att.filename)
                        }
                        className="flex w-full items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-left text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
                      >
                        <FileText className="h-4 w-4 text-teal-700" />
                        <span>{att.label || att.filename}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
