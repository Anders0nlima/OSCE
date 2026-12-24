import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Calendar, ClipboardList, Plus, Smartphone, Stethoscope, Trash2, Users } from "lucide-react";
import { ApiError, examsApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import type { ExamShift, ExamStatus, ExamSummary } from "../types/osce";

const SHIFT_LABELS: Record<ExamShift, string> = {
  MANHA: "Manhã",
  TARDE: "Tarde",
  UNICO: "Único",
};

const STATUS_META: Record<ExamStatus, { label: string; cls: string }> = {
  DRAFT: { label: "Rascunho", cls: "bg-slate-100 text-slate-700" },
  OPEN: { label: "Aberta", cls: "bg-emerald-50 text-emerald-700" },
  CLOSED: { label: "Encerrada", cls: "bg-amber-50 text-amber-800" },
  PUBLISHED: { label: "Publicada", cls: "bg-indigo-50 text-indigo-700" },
};

export function ProfessorDashboardPage() {
  const navigate = useNavigate();
  const [exams, setExams] = useState<ExamSummary[]>([]);
  const [termFilter, setTermFilter] = useState("");
  const [shiftFilter, setShiftFilter] = useState<ExamShift | "">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadExams = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await examsApi.list({
        academic_term: termFilter.trim() || undefined,
        shift: shiftFilter,
      });
      setExams(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar avaliações.");
    } finally {
      setLoading(false);
    }
  }, [termFilter, shiftFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadExams();
    }, 200);
    return () => window.clearTimeout(timer);
  }, [loadExams]);

  const handleDelete = async (exam: ExamSummary) => {
    if (!window.confirm(`Deseja excluir o rascunho "${exam.title}"?`)) return;
    try {
      await examsApi.remove(exam.id);
      await loadExams();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível excluir a avaliação.");
    }
  };

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800">
              <Stethoscope className="h-3.5 w-3.5" />
              Painel Docente — Esteira de Avaliações
            </span>
            <h1 className="mt-2 text-2xl font-bold text-slate-900">Avaliações (OSCE)</h1>
            <p className="mt-0.5 text-sm text-slate-600">
              Crie provas por turno, vincule professores avaliadores e importe as turmas
              participantes com salvamento automático em rascunho.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => navigate("/avaliar")}
              className="inline-flex items-center gap-2 rounded-xl border border-teal-700 bg-white px-4 py-2.5 text-sm font-semibold text-teal-800 shadow-sm transition hover:bg-teal-50"
            >
              <Smartphone className="h-4 w-4" />
              Aplicar Prova (Celular)
            </button>
            <button
              type="button"
              onClick={() => navigate("/professor/osce/novo")}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-800"
            >
              <Plus className="h-4 w-4" />
              Nova Avaliação (OSCE)
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <input
            type="text"
            value={termFilter}
            onChange={(e) => setTermFilter(e.target.value)}
            placeholder="Filtrar por período (ex: 2026.1)"
            className="min-w-[200px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
          />
          <select
            value={shiftFilter}
            onChange={(e) => setShiftFilter(e.target.value as ExamShift | "")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-600"
          >
            <option value="">Todos os turnos</option>
            <option value="MANHA">Manhã</option>
            <option value="TARDE">Tarde</option>
            <option value="UNICO">Turno Único</option>
          </select>
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Carregando avaliações...
          </div>
        ) : exams.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
            <ClipboardList className="mx-auto h-10 w-10 text-slate-400" />
            <h2 className="mt-3 text-base font-semibold text-slate-900">
              Nenhuma avaliação cadastrada ainda
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Clique em <strong>Nova Avaliação (OSCE)</strong> para abrir a esteira de criação.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {exams.map((exam) => {
              const statusMeta = STATUS_META[exam.status];
              return (
                <div
                  key={exam.id}
                  className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-teal-300"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="text-xs font-semibold uppercase tracking-wide text-teal-700">
                          {exam.discipline} · {exam.academic_term} · Turno {SHIFT_LABELS[exam.shift]}
                        </span>
                        <h2 className="mt-1 text-lg font-bold text-slate-900">{exam.title}</h2>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusMeta.cls}`}
                      >
                        {statusMeta.label}
                      </span>
                    </div>

                    <div className="mt-4 flex flex-wrap gap-4 text-xs text-slate-600">
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="h-3.5 w-3.5 text-slate-400" />
                        {exam.exam_date || "Data a definir"}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <ClipboardList className="h-3.5 w-3.5 text-slate-400" />
                        {exam.stations_count} estação(ões)
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Stethoscope className="h-3.5 w-3.5 text-slate-400" />
                        {exam.staff_count} docente(s)
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Users className="h-3.5 w-3.5 text-slate-400" />
                        {exam.students_count} estudante(s)
                      </span>
                    </div>
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-3">
                    <div className="flex flex-wrap gap-2">
                      <Link
                        to={`/professor/osce/${exam.id}`}
                        className="rounded-lg bg-teal-50 px-3.5 py-1.5 text-xs font-semibold text-teal-800 transition hover:bg-teal-100"
                      >
                        Abrir Esteira
                      </Link>
                      {exam.status !== "DRAFT" && (
                        <Link
                          to={`/professor/osce/${exam.id}/conferencia`}
                          className="rounded-lg bg-indigo-50 px-3.5 py-1.5 text-xs font-semibold text-indigo-800 transition hover:bg-indigo-100"
                        >
                          Conferência / Notas
                        </Link>
                      )}
                    </div>

                    {exam.status === "DRAFT" && (
                      <button
                        type="button"
                        onClick={() => handleDelete(exam)}
                        className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Excluir
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AppLayout>
  );
}
