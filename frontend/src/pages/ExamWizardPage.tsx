import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  FileSpreadsheet,
  GraduationCap,
  LockOpen,
  Printer,
  RotateCcw,
  Save,
  Search,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { ApiError, examsApi, usersApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import { PrintKitModal } from "../components/PrintKitModal";
import { StationsStagePanel } from "../components/StationsStagePanel";
import { UserImportPanel } from "../components/UserImportPanel";
import type { User } from "../types/auth";
import type {
  ExamCreatePayload,
  ExamDetail,
  ExamReadiness,
  ExamShift,
  GradingRule,
  StaffRole,
} from "../types/osce";

type WizardTab = "basic" | "staff" | "students" | "stations";

const STAFF_ROLE_LABELS: Record<StaffRole, string> = {
  COORDINATOR: "Coordenador",
  EDITOR: "Editor",
  EVALUATOR: "Avaliador",
};

const DEFAULT_FORM: ExamCreatePayload = {
  title: "",
  academic_term: "2026.1",
  discipline: "MD11",
  semester: "11º Semestre",
  exam_date: "",
  shift: "MANHA",
  station_duration_minutes: 10,
  grading_rule: "PROPORTIONAL_SCALE",
  target_scale: 10,
  floor_at_zero: true,
};

export function ExamWizardPage() {
  const { examId } = useParams<{ examId: string }>();
  const navigate = useNavigate();
  const isNew = !examId || examId === "novo";

  const [activeTab, setActiveTab] = useState<WizardTab>("basic");
  const [exam, setExam] = useState<ExamDetail | null>(null);
  const [form, setForm] = useState<ExamCreatePayload>(DEFAULT_FORM);
  const [loading, setLoading] = useState(!isNew);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Etapa 2: busca de docentes
  const [profSearch, setProfSearch] = useState("");
  const [profCandidates, setProfCandidates] = useState<User[]>([]);
  const [selectedProfId, setSelectedProfId] = useState<number | "">("");
  const [selectedStaffRole, setSelectedStaffRole] = useState<StaffRole>("EVALUATOR");
  const [stationNumber, setStationNumber] = useState<string>("");

  // Etapa 3: busca de estudantes na base
  const [stuSearch, setStuSearch] = useState("");
  const [stuCandidates, setStuCandidates] = useState<User[]>([]);
  const [selectedStudentIds, setSelectedStudentIds] = useState<number[]>([]);
  const [enrolledFilter, setEnrolledFilter] = useState("");

  const [readiness, setReadiness] = useState<ExamReadiness | null>(null);
  const [openingExam, setOpeningExam] = useState(false);
  const [showPrintModal, setShowPrintModal] = useState(false);

  const skipNextAutoSave = useRef(true);

  const loadExam = useCallback(async (id: number) => {
    setLoading(true);
    setError(null);
    try {
      const data = await examsApi.get(id);
      skipNextAutoSave.current = true;
      setExam(data);
      setForm({
        title: data.title,
        academic_term: data.academic_term,
        discipline: data.discipline,
        semester: data.semester || "",
        exam_date: data.exam_date || "",
        shift: data.shift,
        station_duration_minutes: data.station_duration_minutes,
        grading_rule: data.grading_rule,
        target_scale: data.target_scale,
        floor_at_zero: data.floor_at_zero,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar OSCE.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isNew && examId) {
      loadExam(Number(examId));
    }
  }, [isNew, examId, loadExam]);

  // Auto-save em rascunho na Etapa 1 quando o OSCE ja existe
  useEffect(() => {
    if (isNew || !exam) return;
    if (skipNextAutoSave.current) {
      skipNextAutoSave.current = false;
      return;
    }

    const timer = window.setTimeout(async () => {
      if (!form.title.trim() || !form.academic_term.trim() || !form.discipline.trim()) return;
      setSaveState("saving");
      try {
        const updated = await examsApi.update(exam.id, {
          ...form,
          exam_date: form.exam_date || null,
          semester: form.semester || null,
        });
        setExam(updated);
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    }, 800);

    return () => window.clearTimeout(timer);
  }, [form, isNew, exam?.id]);

  // Busca professores disponiveis para Etapa 2
  useEffect(() => {
    if (activeTab !== "staff" || !exam) return;
    const timer = window.setTimeout(async () => {
      try {
        const [profs, admins] = await Promise.all([
          usersApi.list({ search: profSearch.trim(), role: "PROFESSOR", activeOnly: true, limit: 50 }),
          usersApi.list({ search: profSearch.trim(), role: "ADMIN", activeOnly: true, limit: 20 }),
        ]);
        const merged = [...profs.items, ...admins.items];
        setProfCandidates(merged);
      } catch {
        // silencioso
      }
    }, 200);
    return () => window.clearTimeout(timer);
  }, [activeTab, profSearch, exam]);

  // Busca estudantes da base para Etapa 3
  useEffect(() => {
    if (activeTab !== "students" || !exam) return;
    const timer = window.setTimeout(async () => {
      try {
        const res = await usersApi.list({
          search: stuSearch.trim(),
          role: "STUDENT",
          activeOnly: true,
          limit: 100,
        });
        setStuCandidates(res.items);
      } catch {
        // silencioso
      }
    }, 200);
    return () => window.clearTimeout(timer);
  }, [activeTab, stuSearch, exam]);

  const handleCreateOrSaveBasic = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaveState("saving");
    const payload: ExamCreatePayload = {
      ...form,
      title: form.title.trim(),
      academic_term: form.academic_term.trim(),
      discipline: form.discipline.trim(),
      semester: form.semester?.trim() || null,
      exam_date: form.exam_date || null,
    };

    try {
      if (isNew || !exam) {
        const created = await examsApi.create(payload);
        setSaveState("saved");
        navigate(`/professor/osce/${created.id}`, { replace: true });
      } else {
        const updated = await examsApi.update(exam.id, payload);
        setExam(updated);
        setSaveState("saved");
      }
    } catch (err) {
      setSaveState("error");
      setError(err instanceof ApiError ? err.message : "Erro ao salvar rascunho.");
    }
  };

  const handleAddStaff = async () => {
    if (!exam || !selectedProfId) return;
    setError(null);
    try {
      const updated = await examsApi.upsertStaff(exam.id, {
        user_id: Number(selectedProfId),
        staff_role: selectedStaffRole,
        assigned_station_number: stationNumber ? Number(stationNumber) : null,
      });
      setExam(updated);
      setSelectedProfId("");
      setStationNumber("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao vincular docente.");
    }
  };

  const handleRemoveStaff = async (userId: number) => {
    if (!exam) return;
    setError(null);
    try {
      const updated = await examsApi.removeStaff(exam.id, userId);
      setExam(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao remover docente.");
    }
  };

  const handleEnrollSelectedStudents = async () => {
    if (!exam || selectedStudentIds.length === 0) return;
    setError(null);
    try {
      const updated = await examsApi.enrollStudents(exam.id, selectedStudentIds);
      setExam(updated);
      setSelectedStudentIds([]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao vincular estudantes.");
    }
  };

  const handleRemoveStudent = async (userId: number) => {
    if (!exam) return;
    setError(null);
    try {
      const updated = await examsApi.removeStudent(exam.id, userId);
      setExam(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao remover estudante.");
    }
  };

  const handleOpenExam = async () => {
    if (!exam) return;
    setError(null);
    setOpeningExam(true);
    try {
      const check = await examsApi.getReadiness(exam.id);
      if (!check.is_ready) {
        setReadiness(check);
        return;
      }
      setReadiness(null);
      if (
        !window.confirm(
          "Confirma a abertura desta avaliação para aplicação em sala pelos avaliadores?"
        )
      ) {
        return;
      }
      const opened = await examsApi.openExam(exam.id);
      setExam(opened);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao abrir prova.");
    } finally {
      setOpeningExam(false);
    }
  };

  const handleBackToDraft = async () => {
    if (!exam) return;
    setError(null);
    try {
      const updated = await examsApi.backToDraft(exam.id);
      setExam(updated);
      setReadiness(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao voltar para rascunho.");
    }
  };

  const handleStationsCountChange = useCallback((count: number) => {
    setExam((prev) => (prev ? { ...prev, stations_count: count } : prev));
  }, []);

  const enrolledIds = new Set(exam?.enrolled_students.map((s) => s.user_id) || []);
  const filteredEnrolled = (exam?.enrolled_students || []).filter((st) => {
    const q = enrolledFilter.trim().toLowerCase();
    if (!q) return true;
    return (
      st.user.name.toLowerCase().includes(q) ||
      st.user.email.toLowerCase().includes(q) ||
      (st.user.registration_number || "").toLowerCase().includes(q)
    );
  });

  const tabs: { id: WizardTab; label: string; badge?: string }[] = [
    { id: "basic", label: "1. Dados Básicos" },
    { id: "staff", label: "2. Equipe Docente", badge: exam ? String(exam.staff_count) : undefined },
    {
      id: "students",
      label: "3. Turma Participante",
      badge: exam ? String(exam.students_count) : undefined,
    },
    {
      id: "stations",
      label: "4. Estações e Checklists",
      badge: exam ? String(exam.stations_count) : undefined,
    },
  ];

  return (
    <AppLayout>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              to="/professor"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Voltar
            </Link>
            <div>
              <h1 className="text-xl font-bold text-slate-900">
                {isNew ? "Novo OSCE (Rascunho)" : exam?.title || "Carregando..."}
              </h1>
              <p className="text-xs text-slate-500">
                Esteira flexível — navegue livremente entre as etapas com salvamento automático.
              </p>
            </div>
          </div>

          {!isNew && exam && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-medium text-slate-600 shadow-sm ring-1 ring-slate-200">
                {saveState === "saving" && "Salvando rascunho..."}
                {saveState === "saved" && (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />
                    Rascunho salvo
                  </>
                )}
                {saveState === "error" && (
                  <span className="text-red-600">Erro ao salvar automaticamente</span>
                )}
                {saveState === "idle" && "Rascunho sincronizado"}
              </span>

              <button
                type="button"
                onClick={() => setShowPrintModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Printer className="h-3.5 w-3.5 text-teal-700" />
                Kit de Impressão
              </button>

              {exam.status === "DRAFT" ? (
                <button
                  type="button"
                  disabled={openingExam}
                  onClick={handleOpenExam}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:opacity-60"
                >
                  <LockOpen className="h-3.5 w-3.5" />
                  {openingExam ? "Validando..." : "Abrir Prova"}
                </button>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800">
                    {exam.status === "OPEN"
                      ? "Prova Aberta"
                      : exam.status === "CLOSED"
                        ? "Aplicação Encerrada"
                        : "Publicada"}
                  </span>
                  <Link
                    to={`/professor/osce/${exam.id}/conferencia`}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5" />
                    Conferência &amp; Notas
                  </Link>
                  {exam.status === "OPEN" && (
                    <button
                      type="button"
                      onClick={handleBackToDraft}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Voltar p/ Rascunho
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Barra de navegacao da Esteira */}
        <div className="flex gap-2 overflow-x-auto rounded-xl border border-slate-200 bg-white p-2 shadow-sm">
          {tabs.map((tab) => {
            const disabled = isNew && tab.id !== "basic";
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                disabled={disabled}
                onClick={() => setActiveTab(tab.id)}
                className={`flex shrink-0 items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-teal-700 text-white"
                    : disabled
                      ? "cursor-not-allowed text-slate-400"
                      : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <span>{tab.label}</span>
                {tab.badge !== undefined && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                      active ? "bg-teal-600 text-white" : "bg-slate-200 text-slate-700"
                    }`}
                  >
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {readiness && !readiness.is_ready && (
          <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
            <div className="flex items-center justify-between gap-2">
              <p className="flex items-center gap-2 font-semibold">
                <AlertTriangle className="h-4 w-4 text-amber-700" />
                Trava de Segurança: complete os itens abaixo antes de abrir a prova
              </p>
              <button
                type="button"
                onClick={() => setReadiness(null)}
                className="text-xs font-medium text-amber-800 hover:underline"
              >
                Fechar
              </button>
            </div>
            <ul className="space-y-1.5">
              {readiness.issues.map((issue, idx) => (
                <li key={idx} className="flex flex-wrap items-center justify-between gap-2">
                  <span>• {issue.message}</span>
                  <button
                    type="button"
                    onClick={() => setActiveTab(issue.step)}
                    className="rounded-md bg-white px-2.5 py-1 text-xs font-semibold text-amber-900 ring-1 ring-amber-300 hover:bg-amber-100"
                  >
                    Ir para etapa
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Carregando dados da avaliação...
          </div>
        ) : (
          <>
            {activeTab === "basic" && (
              <form
                onSubmit={handleCreateOrSaveBasic}
                className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
              >
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Título da Avaliação *
                    </label>
                    <input
                      type="text"
                      required
                      value={form.title}
                      onChange={(e) => setForm({ ...form, title: e.target.value })}
                      placeholder="Ex: OSCE MD11 26.1 - Manhã"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Período Letivo *
                    </label>
                    <input
                      type="text"
                      required
                      value={form.academic_term}
                      onChange={(e) => setForm({ ...form, academic_term: e.target.value })}
                      placeholder="Ex: 2026.1"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Disciplina / Módulo *
                    </label>
                    <input
                      type="text"
                      required
                      value={form.discipline}
                      onChange={(e) => setForm({ ...form, discipline: e.target.value })}
                      placeholder="Ex: MD11"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Semestre do Curso
                    </label>
                    <input
                      type="text"
                      value={form.semester || ""}
                      onChange={(e) => setForm({ ...form, semester: e.target.value })}
                      placeholder="Ex: 11º Semestre"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Data da Prova
                    </label>
                    <input
                      type="date"
                      value={form.exam_date || ""}
                      onChange={(e) => setForm({ ...form, exam_date: e.target.value })}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Turno</label>
                    <select
                      value={form.shift}
                      onChange={(e) => setForm({ ...form, shift: e.target.value as ExamShift })}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                    >
                      <option value="MANHA">Manhã (OSCE separado)</option>
                      <option value="TARDE">Tarde (OSCE separado)</option>
                      <option value="UNICO">Turno Único</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Duração Padrão por Estação (min)
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={120}
                      value={form.station_duration_minutes}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          station_duration_minutes: Number(e.target.value) || 10,
                        })
                      }
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Composição da Nota Final
                    </label>
                    <select
                      value={form.grading_rule}
                      onChange={(e) =>
                        setForm({ ...form, grading_rule: e.target.value as GradingRule })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                    >
                      <option value="PROPORTIONAL_SCALE">
                        Escala Proporcional (ex: converter soma para 0–10)
                      </option>
                      <option value="SIMPLE_AVERAGE">Média Simples das Estações</option>
                      <option value="WEIGHTED_AVERAGE">Média Ponderada das Estações</option>
                      <option value="SUM">Soma Direta das Estações</option>
                    </select>
                  </div>

                  {form.grading_rule === "PROPORTIONAL_SCALE" && (
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Nota Máxima da Escala Final
                      </label>
                      <input
                        type="number"
                        step="0.5"
                        min={1}
                        max={1000}
                        value={form.target_scale}
                        onChange={(e) =>
                          setForm({ ...form, target_scale: Number(e.target.value) || 10 })
                        }
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                  )}
                </div>

                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={form.floor_at_zero}
                    onChange={(e) => setForm({ ...form, floor_at_zero: e.target.checked })}
                    className="h-4 w-4 rounded border-slate-300 text-teal-700"
                  />
                  Travar nota mínima de cada estação em 0,0 (mesmo se penalidades somarem negativo)
                </label>

                <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
                  <button
                    type="submit"
                    className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800"
                  >
                    <Save className="h-4 w-4" />
                    {isNew ? "Criar Rascunho e Liberar Abas" : "Salvar Rascunho"}
                  </button>
                </div>
              </form>
            )}

            {activeTab === "staff" && exam && (
              <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">Equipe Docente</h2>
                  <p className="text-sm text-slate-600">
                    Vincule coordenadores, editores e avaliadores alocados por estação.
                  </p>
                </div>

                <div className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 md:grid-cols-12">
                  <div className="md:col-span-5">
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Buscar docente cadastrado
                    </label>
                    <input
                      type="text"
                      value={profSearch}
                      onChange={(e) => setProfSearch(e.target.value)}
                      placeholder="Filtrar por nome ou e-mail..."
                      className="mb-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm outline-none focus:border-teal-600"
                    />
                    <select
                      value={selectedProfId}
                      onChange={(e) =>
                        setSelectedProfId(e.target.value ? Number(e.target.value) : "")
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                    >
                      <option value="">Selecione um professor...</option>
                      {profCandidates.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.email})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="md:col-span-3">
                    <label className="mb-1 block text-xs font-medium text-slate-700">Papel</label>
                    <select
                      value={selectedStaffRole}
                      onChange={(e) => setSelectedStaffRole(e.target.value as StaffRole)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                    >
                      <option value="EVALUATOR">Avaliador</option>
                      <option value="EDITOR">Editor</option>
                      <option value="COORDINATOR">Coordenador</option>
                    </select>
                  </div>

                  <div className="md:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-700">
                      Estação Nº
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={stationNumber}
                      onChange={(e) => setStationNumber(e.target.value)}
                      placeholder="Opcional"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  <div className="flex items-end md:col-span-2">
                    <button
                      type="button"
                      disabled={!selectedProfId}
                      onClick={handleAddStaff}
                      className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-teal-700 px-3 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                    >
                      <UserPlus className="h-4 w-4" />
                      Vincular
                    </button>
                  </div>
                </div>

                <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                  {exam.staff_members.map((member) => (
                    <div
                      key={member.id}
                      className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                    >
                      <div>
                        <p className="font-medium text-slate-900">{member.user.name}</p>
                        <p className="text-xs text-slate-500">{member.user.email}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-semibold text-teal-800">
                          {STAFF_ROLE_LABELS[member.staff_role]}
                        </span>
                        {member.assigned_station_number && (
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                            Estação {member.assigned_station_number}
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => handleRemoveStaff(member.user_id)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                          title="Remover docente"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {activeTab === "students" && exam && (
              <div className="space-y-5">
                <UserImportPanel
                  title="Importar Planilha da Turma (.xlsx / .csv)"
                  subtitle="Alunos já cadastrados no sistema são reaproveitados automaticamente sem duplicidade."
                  onImport={(file, _defaultRole, dryRun) =>
                    examsApi.importStudents(exam.id, file, dryRun)
                  }
                  onSuccess={() => loadExam(exam.id)}
                />

                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                    <Users className="h-5 w-5 text-teal-700" />
                    Ou Selecionar Estudantes Já Cadastrados na Base
                  </h3>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <div className="relative min-w-[240px] flex-1">
                      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        type="text"
                        value={stuSearch}
                        onChange={(e) => setStuSearch(e.target.value)}
                        placeholder="Buscar por nome, matrícula ou e-mail..."
                        className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <button
                      type="button"
                      disabled={selectedStudentIds.length === 0}
                      onClick={handleEnrollSelectedStudents}
                      className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                    >
                      Vincular Selecionados ({selectedStudentIds.length})
                    </button>
                  </div>

                  <div className="mt-3 max-h-48 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                    {stuCandidates.length === 0 ? (
                      <p className="p-3 text-xs text-slate-500">
                        Nenhum estudante encontrado na base para esta busca.
                      </p>
                    ) : (
                      stuCandidates.map((s) => {
                        const already = enrolledIds.has(s.id);
                        const checked = selectedStudentIds.includes(s.id);
                        return (
                          <label
                            key={s.id}
                            className={`flex cursor-pointer items-center justify-between px-3 py-2 text-sm ${
                              already ? "bg-slate-50 text-slate-400" : "hover:bg-slate-50"
                            }`}
                          >
                            <div className="flex items-center gap-2.5">
                              <input
                                type="checkbox"
                                disabled={already}
                                checked={already || checked}
                                onChange={(e) => {
                                  if (e.target.checked) {
                                    setSelectedStudentIds((prev) => [...prev, s.id]);
                                  } else {
                                    setSelectedStudentIds((prev) =>
                                      prev.filter((id) => id !== s.id)
                                    );
                                  }
                                }}
                                className="h-4 w-4 rounded border-slate-300 text-teal-700"
                              />
                              <span className="font-medium">{s.name}</span>
                              <span className="text-xs text-slate-500">
                                {s.registration_number ? `Mat. ${s.registration_number}` : s.email}
                              </span>
                            </div>
                            {already && (
                              <span className="text-xs font-medium text-teal-700">Já na turma</span>
                            )}
                          </label>
                        );
                      })
                    )}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                    <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                      <GraduationCap className="h-5 w-5 text-teal-700" />
                      Turma Vinculada ({exam.students_count})
                    </h3>
                    <input
                      type="text"
                      value={enrolledFilter}
                      onChange={(e) => setEnrolledFilter(e.target.value)}
                      placeholder="Filtrar turma vinculada..."
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm outline-none focus:border-teal-600"
                    />
                  </div>

                  {filteredEnrolled.length === 0 ? (
                    <p className="py-4 text-center text-sm text-slate-500">
                      Nenhum estudante vinculado ainda.
                    </p>
                  ) : (
                    <div className="max-h-72 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                      {filteredEnrolled.map((st) => (
                        <div
                          key={st.id}
                          className="flex items-center justify-between px-4 py-2.5 text-sm"
                        >
                          <div>
                            <p className="font-medium text-slate-900">{st.user.name}</p>
                            <p className="text-xs text-slate-500">
                              {st.user.email}
                              {st.user.registration_number
                                ? ` · Mat. ${st.user.registration_number}`
                                : ""}
                            </p>
                          </div>
                          {exam.status === "DRAFT" && (
                            <button
                              type="button"
                              onClick={() => handleRemoveStudent(st.user_id)}
                              className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                              title="Remover da turma"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {activeTab === "stations" && exam && (
              <StationsStagePanel
                examId={exam.id}
                examStatus={exam.status}
                showWeightField={exam.grading_rule === "WEIGHTED_AVERAGE"}
                onStationsCountChange={handleStationsCountChange}
              />
            )}
          </>
        )}
      </div>

      {showPrintModal && exam && (
        <PrintKitModal
          examId={exam.id}
          examTitle={exam.title}
          discipline={exam.discipline}
          onClose={() => setShowPrintModal(false)}
        />
      )}
    </AppLayout>
  );
}
