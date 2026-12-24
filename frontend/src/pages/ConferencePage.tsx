import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  ClipboardEdit,
  Download,
  EyeOff,
  FileSpreadsheet,
  History,
  Lock,
  MessageSquareText,
  Printer,
  RotateCcw,
  Search,
  Send,
  UserCheck,
  UserX,
  X,
} from "lucide-react";
import { ApiError, conferenceApi, stationsApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import { PrintKitModal } from "../components/PrintKitModal";
import type {
  AuditLogEntry,
  ChecklistItem,
  ChecklistOption,
  ConferenceCell,
  ConferenceStudentRow,
  ExamConferenceResponse,
  ImpactedEvaluationItem,
  Station,
} from "../types/osce";

type TabId = "matrix" | "revisions" | "audit";

export function ConferencePage() {
  const { examId: examIdStr } = useParams<{ examId: string }>();
  const examId = Number(examIdStr);

  const [tab, setTab] = useState<TabId>("matrix");
  const [conference, setConference] = useState<ExamConferenceResponse | null>(null);
  const [stations, setStations] = useState<Station[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filtros da matriz
  const [search, setSearch] = useState("");
  const [rowFilter, setRowFilter] = useState<"all" | "pending" | "absent">("all");

  // Modal de correcao individual
  const [adjustCtx, setAdjustCtx] = useState<{
    studentName: string;
    station: Station;
    cell: ConferenceCell;
  } | null>(null);
  const [adjAnswers, setAdjAnswers] = useState<Record<string, string>>({});
  const [adjFeedback, setAdjFeedback] = useState("");
  const [adjInternal, setAdjInternal] = useState("");
  const [adjJust, setAdjJust] = useState("");
  const [savingAdj, setSavingAdj] = useState(false);

  // Aba Revisao de Gabarito
  const [revStationId, setRevStationId] = useState<number | null>(null);
  const [annulCtx, setAnnulCtx] = useState<{
    stationId: number;
    item: ChecklistItem;
    mode: "REMOVE_FROM_TOTAL" | "GRANT_FULL_POINTS" | "RESTORE";
  } | null>(null);
  const [editItemCtx, setEditItemCtx] = useState<{
    stationId: number;
    item: ChecklistItem;
    options: ChecklistOption[];
  } | null>(null);
  const [revJust, setRevJust] = useState("");
  const [savingRev, setSavingRev] = useState(false);

  // Modal de alunos impactados com observacoes
  const [impactedList, setImpactedList] = useState<ImpactedEvaluationItem[] | null>(null);
  const [impactedTitle, setImpactedTitle] = useState("");

  // Kit de impressao e liberacao de resultados
  const [showPrintModal, setShowPrintModal] = useState(false);
  const [showPublishModal, setShowPublishModal] = useState(false);
  const [notifyByEmail, setNotifyByEmail] = useState(true);
  const [publishing, setPublishing] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [conf, stList, logs] = await Promise.all([
        conferenceApi.getConference(examId),
        stationsApi.listByExam(examId),
        conferenceApi.listAuditLogs(examId),
      ]);
      setConference(conf);
      setStations(stList);
      setAuditLogs(logs);
      if (stList.length > 0) {
        setRevStationId((prev) =>
          prev && stList.some((s) => s.id === prev) ? prev : stList[0].id
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar conferência.");
    } finally {
      setLoading(false);
    }
  }, [examId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const stationsById = useMemo(
    () => new Map(stations.map((s) => [s.id, s])),
    [stations]
  );

  const filteredRows = useMemo(() => {
    if (!conference) return [];
    const q = search.trim().toLowerCase();
    return conference.rows.filter((row) => {
      if (rowFilter === "absent" && row.student_status !== "ABSENT") return false;
      if (
        rowFilter === "pending" &&
        !row.cells.some((c) => c.cell_status === "PENDING")
      ) {
        return false;
      }
      if (!q) return true;
      return (
        row.name.toLowerCase().includes(q) ||
        row.email.toLowerCase().includes(q) ||
        (row.registration_number || "").toLowerCase().includes(q)
      );
    });
  }, [conference, search, rowFilter]);

  const showTempNotice = (msg: string) => {
    setNotice(msg);
    window.setTimeout(() => setNotice(null), 5000);
  };

  const handleCloseOrReopen = async () => {
    if (!conference) return;
    setError(null);
    try {
      if (conference.status === "OPEN") {
        if (!window.confirm("Encerrar aplicação em sala para conferência pós-prova?")) return;
        const updated = await conferenceApi.closeExam(examId);
        setConference(updated);
        showTempNotice("Aplicação encerrada. Você pode revisar gabaritos e exportar o Excel.");
      } else if (conference.status === "CLOSED") {
        const updated = await conferenceApi.reopenApplication(examId);
        setConference(updated);
        showTempNotice("Aplicação reaberta.");
      }
      setAuditLogs(await conferenceApi.listAuditLogs(examId));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao alterar status da prova.");
    }
  };

  const handleToggleAbsence = async (row: ConferenceStudentRow) => {
    const nextStatus = row.student_status === "ABSENT" ? "ENROLLED" : "ABSENT";
    setError(null);
    try {
      const updated = await conferenceApi.updateAbsence(
        examId,
        row.student_id,
        nextStatus,
        nextStatus === "ABSENT" ? "Marcado como ausente na conferência" : "Presença restaurada"
      );
      setConference(updated);
      setAuditLogs(await conferenceApi.listAuditLogs(examId));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao atualizar presença.");
    }
  };

  const openAdjustModal = (studentName: string, cell: ConferenceCell) => {
    const st = stationsById.get(cell.station_id);
    if (!st || !cell.evaluation_id) return;
    setAdjustCtx({ studentName, station: st, cell });
    setAdjAnswers({ ...cell.current_answers });
    setAdjFeedback(cell.student_feedback || "");
    setAdjInternal(cell.internal_note || "");
    setAdjJust("");
  };

  const handleSaveAdjust = async (e: FormEvent) => {
    e.preventDefault();
    if (!adjustCtx || !adjustCtx.cell.evaluation_id) return;
    setSavingAdj(true);
    setError(null);
    try {
      await conferenceApi.adjustEvaluation(examId, adjustCtx.cell.evaluation_id, {
        current_answers: adjAnswers,
        student_feedback: adjFeedback,
        internal_note: adjInternal,
        justification: adjJust,
      });
      setAdjustCtx(null);
      await loadAll();
      showTempNotice("Avaliação individual atualizada e registrada na auditoria.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao corrigir avaliação.");
    } finally {
      setSavingAdj(false);
    }
  };

  const handleConfirmAnnul = async (e: FormEvent) => {
    e.preventDefault();
    if (!annulCtx) return;
    setSavingRev(true);
    setError(null);
    try {
      const res = await conferenceApi.annulItem(examId, {
        station_id: annulCtx.stationId,
        item_id: annulCtx.item.id,
        mode: annulCtx.mode,
        justification: revJust,
      });
      setAnnulCtx(null);
      setRevJust("");
      await loadAll();
      showTempNotice(`${res.message} (${res.affected_evaluations} ficha(s) recalculada(s))`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao aplicar revisão.");
    } finally {
      setSavingRev(false);
    }
  };

  const handleConfirmEditItem = async (e: FormEvent) => {
    e.preventDefault();
    if (!editItemCtx) return;
    setSavingRev(true);
    setError(null);
    try {
      const res = await conferenceApi.updateItemScoring(examId, {
        station_id: editItemCtx.stationId,
        item_id: editItemCtx.item.id,
        options: editItemCtx.options,
        eliminatory_option_id: editItemCtx.item.eliminatory_option_id,
        justification: revJust,
      });
      setEditItemCtx(null);
      setRevJust("");
      await loadAll();
      showTempNotice(`${res.message} (${res.affected_evaluations} ficha(s) recalculada(s))`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao atualizar pontuação.");
    } finally {
      setSavingRev(false);
    }
  };

  const handleViewImpacted = async (stationId: number, onlyWithNotes: boolean, title: string) => {
    setError(null);
    try {
      const list = await conferenceApi.listImpacted(examId, stationId, { onlyWithNotes });
      setImpactedTitle(title);
      setImpactedList(list);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao listar fichas impactadas.");
    }
  };

  const handlePublishResults = async () => {
    if (!conference) return;
    setPublishing(true);
    setError(null);
    try {
      const res = await conferenceApi.publishResults(conference.exam_id, notifyByEmail);
      setShowPublishModal(false);
      await loadAll();
      showTempNotice(
        `${res.message}${res.notified_count > 0 ? ` (${res.notified_count} e-mail(s) em envio)` : ""}`
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao liberar resultados.");
    } finally {
      setPublishing(false);
    }
  };

  const handleUnpublishResults = async () => {
    if (!conference) return;
    if (!window.confirm("Ocultar novamente os resultados do Portal do Estudante?")) return;
    setError(null);
    try {
      const res = await conferenceApi.unpublishResults(conference.exam_id);
      await loadAll();
      showTempNotice(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao ocultar resultados.");
    }
  };

  const revStation = stations.find((s) => s.id === revStationId) || null;

  return (
    <AppLayout>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              to={`/professor/osce/${examId}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Esteira
            </Link>
            <div>
              <h1 className="text-xl font-bold text-slate-900">
                {conference ? `Conferência & Pós-Prova — ${conference.title}` : "Carregando..."}
              </h1>
              {conference && (
                <p className="text-xs text-slate-500">
                  {conference.discipline} · {conference.academic_term} · Status:{" "}
                  <strong>{conference.status}</strong>
                </p>
              )}
            </div>
          </div>

          {conference && (
            <div className="flex flex-wrap gap-2">
              {conference.status === "OPEN" && (
                <button
                  type="button"
                  onClick={handleCloseOrReopen}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-700 bg-white px-3.5 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-50"
                >
                  <Lock className="h-3.5 w-3.5" />
                  Encerrar Aplicação
                </button>
              )}
              {conference.status === "CLOSED" && (
                <button
                  type="button"
                  onClick={handleCloseOrReopen}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reabrir Aplicação
                </button>
              )}
              <button
                type="button"
                onClick={() => setShowPrintModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Printer className="h-3.5 w-3.5 text-teal-700" />
                Kit PDF
              </button>
              <button
                type="button"
                onClick={() =>
                  conferenceApi.downloadExcel(
                    conference.exam_id,
                    conference.discipline.toLowerCase()
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-teal-700 bg-white px-3.5 py-2 text-xs font-semibold text-teal-800 hover:bg-teal-50"
              >
                <Download className="h-3.5 w-3.5" />
                Exportar Excel (.xlsx)
              </button>
              {(conference.status === "OPEN" || conference.status === "CLOSED") && (
                <button
                  type="button"
                  onClick={() => setShowPublishModal(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-700 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-800"
                >
                  <Send className="h-3.5 w-3.5" />
                  Liberar Resultados
                </button>
              )}
              {conference.status === "PUBLISHED" && (
                <button
                  type="button"
                  onClick={handleUnpublishResults}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <EyeOff className="h-3.5 w-3.5" />
                  Ocultar Resultados
                </button>
              )}
            </div>
          )}
        </div>

        {notice && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* Abas */}
        <div className="flex gap-2 overflow-x-auto rounded-xl border border-slate-200 bg-white p-2 shadow-sm">
          <button
            type="button"
            onClick={() => setTab("matrix")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium ${
              tab === "matrix" ? "bg-teal-700 text-white" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <FileSpreadsheet className="h-4 w-4" />
            Matriz Alunos × Estações
          </button>
          <button
            type="button"
            onClick={() => setTab("revisions")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium ${
              tab === "revisions" ? "bg-teal-700 text-white" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <ClipboardEdit className="h-4 w-4" />
            Revisão de Gabarito
          </button>
          <button
            type="button"
            onClick={() => setTab("audit")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium ${
              tab === "audit" ? "bg-teal-700 text-white" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <History className="h-4 w-4" />
            Auditoria ({auditLogs.length})
          </button>
        </div>

        {loading || !conference ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Carregando painel de conferência...
          </div>
        ) : (
          <>
            {tab === "matrix" && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
                    <p className="text-xs text-slate-500">Estudantes</p>
                    <p className="text-xl font-bold text-slate-900">
                      {conference.summary.total_students}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
                    <p className="text-xs text-slate-500">Ausentes</p>
                    <p className="text-xl font-bold text-slate-700">
                      {conference.summary.absent_students}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
                    <p className="text-xs text-slate-500">Fichas Sincronizadas</p>
                    <p className="text-xl font-bold text-teal-700">
                      {conference.summary.evaluated_cells} / {conference.summary.total_cells}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
                    <p className="text-xs text-slate-500">Pendências</p>
                    <p className="text-xl font-bold text-amber-600">
                      {conference.summary.pending_cells}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
                    <p className="text-xs text-slate-500">Média Geral</p>
                    <p className="text-xl font-bold text-indigo-700">
                      {conference.summary.average_final_grade.toFixed(2)}
                    </p>
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="mb-4 flex flex-wrap items-center gap-3">
                    <div className="relative min-w-[220px] flex-1">
                      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        type="text"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Filtrar por nome ou matrícula..."
                        className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-teal-600"
                      />
                    </div>

                    <select
                      value={rowFilter}
                      onChange={(e) =>
                        setRowFilter(e.target.value as "all" | "pending" | "absent")
                      }
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                    >
                      <option value="all">Todos os estudantes</option>
                      <option value="pending">Com estações pendentes</option>
                      <option value="absent">Marcados como ausentes</option>
                    </select>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-600">
                          <th className="py-2.5 pr-3 font-semibold">Estudante</th>
                          <th className="py-2.5 pr-3 font-semibold">Presença</th>
                          {conference.stations.map((st) => (
                            <th key={st.id} className="px-2 py-2.5 text-center font-semibold">
                              <div>Est. {st.station_number}</div>
                              <div className="text-[10px] font-normal text-slate-400">
                                ({st.evaluated_count}/{conference.summary.total_students})
                              </div>
                            </th>
                          ))}
                          <th className="px-2 py-2.5 text-right font-semibold">Total</th>
                          <th className="pl-2 py-2.5 text-right font-semibold">Nota Final</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filteredRows.map((row) => (
                          <tr key={row.student_id} className="hover:bg-slate-50/70">
                            <td className="py-2.5 pr-3">
                              <p className="font-semibold text-slate-900">{row.name}</p>
                              <p className="text-[11px] text-slate-500">
                                {row.registration_number || row.email}
                              </p>
                            </td>
                            <td className="py-2.5 pr-3">
                              <button
                                type="button"
                                onClick={() => handleToggleAbsence(row)}
                                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                                  row.student_status === "ABSENT"
                                    ? "bg-slate-200 text-slate-700 hover:bg-slate-300"
                                    : "bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                                }`}
                                title="Clique para alternar Ausente / Presente"
                              >
                                {row.student_status === "ABSENT" ? (
                                  <>
                                    <UserX className="h-3 w-3" />
                                    Ausente
                                  </>
                                ) : (
                                  <>
                                    <UserCheck className="h-3 w-3" />
                                    Presente
                                  </>
                                )}
                              </button>
                            </td>
                            {row.cells.map((cell) => (
                              <td key={cell.station_id} className="px-2 py-2 text-center">
                                {cell.cell_status === "EVALUATED" ? (
                                  <button
                                    type="button"
                                    onClick={() => openAdjustModal(row.name, cell)}
                                    className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-bold transition ${
                                      cell.eliminated
                                        ? "bg-red-100 text-red-800 hover:bg-red-200"
                                        : "bg-teal-50 text-teal-800 hover:bg-teal-100"
                                    }`}
                                    title="Clique para inspecionar ou corrigir registro"
                                  >
                                    {(cell.final_score ?? 0).toFixed(2)}
                                    {(cell.student_feedback || cell.internal_note) && (
                                      <MessageSquareText className="h-3 w-3 text-indigo-600" />
                                    )}
                                  </button>
                                ) : cell.cell_status === "ABSENT" ? (
                                  <span className="text-slate-400">Aus.</span>
                                ) : (
                                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                                    Pend.
                                  </span>
                                )}
                              </td>
                            ))}
                            <td className="px-2 py-2 text-right font-medium text-slate-700">
                              {row.total_score.toFixed(2)}
                            </td>
                            <td className="pl-2 py-2 text-right text-sm font-bold text-slate-900">
                              {row.final_grade.toFixed(2)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {tab === "revisions" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-center gap-3">
                    <label className="text-sm font-semibold text-slate-700">Estação:</label>
                    <select
                      value={revStationId || ""}
                      onChange={(e) => setRevStationId(Number(e.target.value))}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium outline-none focus:border-teal-600"
                    >
                      {stations.map((st) => (
                        <option key={st.id} value={st.id}>
                          Estação {st.station_number} — {st.title}
                        </option>
                      ))}
                    </select>
                  </div>

                  {revStation && (
                    <button
                      type="button"
                      onClick={() =>
                        handleViewImpacted(
                          revStation.id,
                          true,
                          `Fichas com observações — Estação ${revStation.station_number}`
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 hover:bg-indigo-100"
                    >
                      <MessageSquareText className="h-3.5 w-3.5" />
                      Ver Alunos com Observações em Texto
                    </button>
                  )}
                </div>

                {revStation &&
                  revStation.checklist_blocks.map((block) => (
                    <div
                      key={block.id}
                      className="space-y-2.5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                    >
                      <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                        <h3 className="text-sm font-bold uppercase text-slate-800">
                          {block.title}
                        </h3>
                        {block.max_score !== null && (
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                            Teto: {block.max_score.toFixed(2)}
                          </span>
                        )}
                      </div>

                      {block.items.map((item) => (
                        <div
                          key={item.id}
                          className={`rounded-xl border p-3.5 ${
                            item.is_annulled
                              ? "border-red-200 bg-red-50/50"
                              : "border-slate-200 bg-slate-50/60"
                          }`}
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="flex items-center gap-2">
                                <p className="text-sm font-semibold text-slate-900">
                                  {item.prompt}
                                </p>
                                {item.is_annulled && (
                                  <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-700">
                                    ANULADO
                                  </span>
                                )}
                              </div>
                              <div className="mt-1.5 flex flex-wrap gap-1.5">
                                {item.options.map((opt) => (
                                  <span
                                    key={opt.id}
                                    className="rounded-md bg-white px-2 py-0.5 text-xs font-medium text-slate-700 ring-1 ring-slate-200"
                                  >
                                    {opt.label}: <strong>{opt.points}</strong>
                                  </span>
                                ))}
                              </div>
                            </div>

                            <div className="flex flex-wrap gap-1.5">
                              {!item.is_annulled ? (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setRevJust("");
                                      setAnnulCtx({
                                        stationId: revStation.id,
                                        item,
                                        mode: "REMOVE_FROM_TOTAL",
                                      });
                                    }}
                                    className="rounded-lg border border-red-300 bg-white px-2.5 py-1 text-xs font-semibold text-red-700 hover:bg-red-50"
                                  >
                                    Anular (Remover)
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setRevJust("");
                                      setAnnulCtx({
                                        stationId: revStation.id,
                                        item,
                                        mode: "GRANT_FULL_POINTS",
                                      });
                                    }}
                                    className="rounded-lg border border-emerald-300 bg-white px-2.5 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                                  >
                                    Pontuar Máx. p/ Todos
                                  </button>
                                </>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setRevJust("");
                                    setAnnulCtx({
                                      stationId: revStation.id,
                                      item,
                                      mode: "RESTORE",
                                    });
                                  }}
                                  className="rounded-lg border border-teal-700 bg-white px-2.5 py-1 text-xs font-semibold text-teal-800 hover:bg-teal-50"
                                >
                                  Restaurar Item
                                </button>
                              )}

                              <button
                                type="button"
                                onClick={() => {
                                  setRevJust("");
                                  setEditItemCtx({
                                    stationId: revStation.id,
                                    item,
                                    options: item.options.map((o) => ({ ...o })),
                                  });
                                }}
                                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                              >
                                Alterar Pontuação
                              </button>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  ))}
              </div>
            )}

            {tab === "audit" && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-base font-bold text-slate-900">
                  Histórico de Auditoria de Alterações
                </h2>
                {auditLogs.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-500">
                    Nenhuma alteração de gabarito ou presença registrada ainda.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {auditLogs.map((log) => (
                      <div
                        key={log.id}
                        className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-sm"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-bold text-indigo-800">
                              {log.action}
                            </span>
                            <span className="font-semibold text-slate-900">
                              {log.target_label}
                            </span>
                          </div>
                          <span className="text-xs text-slate-500">
                            {new Date(log.created_at).toLocaleString("pt-BR")} ·{" "}
                            {log.actor_name}
                          </span>
                        </div>
                        <p className="mt-2 text-xs text-slate-700">
                          <strong>Justificativa:</strong> {log.justification}
                        </p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          Fichas recalculadas/afetadas: {log.affected_count}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>

      {/* Modal: Ajuste Individual */}
      {adjustCtx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h3 className="text-lg font-bold text-slate-900">
                  Correção Individual — {adjustCtx.studentName}
                </h3>
                <p className="text-xs text-slate-500">
                  Estação {adjustCtx.station.station_number} · Original de sala:{" "}
                  <strong>{(adjustCtx.cell.raw_score ?? 0).toFixed(2)} pts</strong> · Vigente:{" "}
                  <strong>{(adjustCtx.cell.final_score ?? 0).toFixed(2)} pts</strong>
                </p>
              </div>
              <button
                type="button"
                onClick={() => setAdjustCtx(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSaveAdjust} className="space-y-4">
              {adjustCtx.station.checklist_blocks.map((blk) => (
                <div key={blk.id} className="space-y-2 rounded-xl border border-slate-200 p-3">
                  <p className="text-xs font-bold uppercase text-slate-600">{blk.title}</p>
                  {blk.items.map((item) => {
                    const key = String(item.id);
                    const rawChoice = adjustCtx.cell.raw_answers[key];
                    const rawOpt = item.options.find((o) => o.id === rawChoice);
                    return (
                      <div
                        key={item.id}
                        className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2 text-xs"
                      >
                        <div className="min-w-[200px] flex-1">
                          <p className="font-medium text-slate-900">{item.prompt}</p>
                          <p className="text-[11px] text-slate-400">
                            Original em sala: {rawOpt ? `${rawOpt.label} (${rawOpt.points})` : "Em branco"}
                          </p>
                        </div>
                        <select
                          value={adjAnswers[key] || ""}
                          onChange={(e) =>
                            setAdjAnswers((prev) => ({ ...prev, [key]: e.target.value }))
                          }
                          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs outline-none focus:border-teal-600"
                        >
                          <option value="">Em branco</option>
                          {item.options.map((opt) => (
                            <option key={opt.id} value={opt.id}>
                              {opt.label} ({opt.points})
                            </option>
                          ))}
                        </select>
                      </div>
                    );
                  })}
                </div>
              ))}

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Observação ao estudante
                  </label>
                  <textarea
                    rows={2}
                    value={adjFeedback}
                    onChange={(e) => setAdjFeedback(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 p-2 text-xs outline-none focus:border-teal-600"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Nota interna
                  </label>
                  <textarea
                    rows={2}
                    value={adjInternal}
                    onChange={(e) => setAdjInternal(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 p-2 text-xs outline-none focus:border-teal-600"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Justificativa obrigatória (para auditoria) *
                </label>
                <input
                  type="text"
                  required
                  minLength={3}
                  value={adjJust}
                  onChange={(e) => setAdjJust(e.target.value)}
                  placeholder="Ex: Revisão conjunta da banca após conferência da folha..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                />
              </div>

              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setAdjustCtx(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={savingAdj}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {savingAdj ? "Salvando..." : "Salvar Correção"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Confirmar Anulacao / Restauracao */}
      {annulCtx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form
            onSubmit={handleConfirmAnnul}
            className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl"
          >
            <h3 className="text-base font-bold text-slate-900">
              {annulCtx.mode === "REMOVE_FROM_TOTAL"
                ? "Anular item (remover do total)"
                : annulCtx.mode === "GRANT_FULL_POINTS"
                  ? "Anular item (conceder pontuação máxima a todos)"
                  : "Restaurar item original"}
            </h3>
            <p className="text-xs text-slate-600">{annulCtx.item.prompt}</p>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Justificativa para auditoria *
              </label>
              <textarea
                rows={3}
                required
                minLength={3}
                value={revJust}
                onChange={(e) => setRevJust(e.target.value)}
                placeholder="Descreva o motivo pactuado pela equipe docente..."
                className="w-full rounded-lg border border-slate-300 p-2.5 text-sm outline-none focus:border-teal-600"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setAnnulCtx(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={savingRev}
                className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
              >
                {savingRev ? "Recalculando..." : "Confirmar e Recalcular"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal: Alterar Pontuacoes do Item */}
      {editItemCtx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form
            onSubmit={handleConfirmEditItem}
            className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-xl"
          >
            <h3 className="text-base font-bold text-slate-900">Alterar Pontuações do Quesito</h3>
            <p className="text-xs text-slate-600">{editItemCtx.item.prompt}</p>

            <div className="space-y-2">
              {editItemCtx.options.map((opt, idx) => (
                <div key={opt.id} className="flex items-center gap-2">
                  <input
                    type="text"
                    required
                    value={opt.label}
                    onChange={(e) =>
                      setEditItemCtx({
                        ...editItemCtx,
                        options: editItemCtx.options.map((o, i) =>
                          i === idx ? { ...o, label: e.target.value } : o
                        ),
                      })
                    }
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm outline-none focus:border-teal-600"
                  />
                  <input
                    type="number"
                    step="0.025"
                    value={opt.points}
                    onChange={(e) =>
                      setEditItemCtx({
                        ...editItemCtx,
                        options: editItemCtx.options.map((o, i) =>
                          i === idx ? { ...o, points: Number(e.target.value) || 0 } : o
                        ),
                      })
                    }
                    className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 text-right text-sm font-semibold outline-none focus:border-teal-600"
                  />
                </div>
              ))}
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Justificativa para auditoria *
              </label>
              <textarea
                rows={2}
                required
                minLength={3}
                value={revJust}
                onChange={(e) => setRevJust(e.target.value)}
                placeholder="Motivo da alteração de pontuação..."
                className="w-full rounded-lg border border-slate-300 p-2.5 text-sm outline-none focus:border-teal-600"
              />
            </div>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditItemCtx(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={savingRev}
                className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
              >
                {savingRev ? "Recalculando..." : "Salvar e Recalcular"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal: Alunos Impactados com Observacoes */}
      {impactedList && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="max-h-[85vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
            <div className="mb-3 flex items-center justify-between border-b border-slate-200 pb-2">
              <h3 className="text-base font-bold text-slate-900">{impactedTitle}</h3>
              <button
                type="button"
                onClick={() => setImpactedList(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {impactedList.length === 0 ? (
              <p className="py-6 text-center text-sm text-slate-500">
                Nenhuma ficha com observação registrada nesta estação.
              </p>
            ) : (
              <div className="space-y-3">
                {impactedList.map((item) => (
                  <div
                    key={item.evaluation_id}
                    className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">{item.student_name}</span>
                      <span className="font-semibold text-teal-800">
                        {item.final_score.toFixed(2)} pts
                      </span>
                    </div>
                    {item.student_feedback && (
                      <p className="mt-1.5 text-slate-700">
                        <strong>Feedback:</strong> {item.student_feedback}
                      </p>
                    )}
                    {item.internal_note && (
                      <p className="mt-1 text-indigo-800">
                        <strong>Nota interna:</strong> {item.internal_note}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
      {showPrintModal && conference && (
        <PrintKitModal
          examId={conference.exam_id}
          examTitle={conference.title}
          discipline={conference.discipline}
          onClose={() => setShowPrintModal(false)}
        />
      )}

      {showPublishModal && conference && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold text-slate-900">
              Liberar Resultados aos Estudantes?
            </h3>
            <p className="text-sm text-slate-600">
              Ao confirmar, todos os <strong>{conference.summary.total_students}</strong>{" "}
              estudantes vinculados passarão a visualizar sua Nota Final, o espelho detalhado dos
              checklists e as observações formativas (notas internas nunca são exibidas).
            </p>
            <label className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs font-medium text-slate-800">
              <input
                type="checkbox"
                checked={notifyByEmail}
                onChange={(e) => setNotifyByEmail(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-700"
              />
              Enviar notificação por e-mail institucional aos estudantes
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowPublishModal(false)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={publishing}
                onClick={handlePublishResults}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-60"
              >
                <Send className="h-3.5 w-3.5" />
                {publishing ? "Liberando..." : "Confirmar Liberação"}
              </button>
            </div>
          </div>
        </div>
      )}
    </AppLayout>
  );
}
