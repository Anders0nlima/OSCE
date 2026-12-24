import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Award, Calendar, ChevronRight, GraduationCap } from "lucide-react";
import { ApiError, studentPortalApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import type { ExamShift, StudentExamSummary } from "../types/osce";

const SHIFT_LABELS: Record<ExamShift, string> = {
  MANHA: "Manhã",
  TARDE: "Tarde",
  UNICO: "Único",
};

export function StudentDashboardPage() {
  const [exams, setExams] = useState<StudentExamSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    studentPortalApi
      .listExams()
      .then(setExams)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Erro ao carregar suas avaliações.")
      )
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-amber-50 p-2.5 text-amber-700">
              <GraduationCap className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-900">Portal do Estudante</h1>
              <p className="text-sm text-slate-600">
                Consulte suas notas, o espelho detalhado dos checklists e os feedbacks formativos
                liberados pelos docentes.
              </p>
            </div>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Carregando avaliações liberadas...
          </div>
        ) : exams.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
            <Award className="mx-auto h-10 w-10 text-slate-400" />
            <h2 className="mt-3 text-base font-semibold text-slate-900">
              Nenhum resultado liberado ainda
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Assim que os professores concluírem os turnos e liberarem as notas, você receberá um
              e-mail institucional e poderá ver seu boletim completo aqui.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {exams.map((exam) => (
              <Link
                key={exam.exam_id}
                to={`/estudante/osce/${exam.exam_id}`}
                className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-teal-500"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span className="text-xs font-semibold uppercase text-teal-700">
                        {exam.discipline} · {exam.academic_term} · Turno {SHIFT_LABELS[exam.shift]}
                      </span>
                      <h2 className="mt-1 text-lg font-bold text-slate-900">{exam.title}</h2>
                    </div>
                    <div className="rounded-xl bg-teal-50 px-3 py-1.5 text-center">
                      <p className="text-[10px] font-semibold uppercase text-teal-700">
                        Nota Final
                      </p>
                      <p className="text-lg font-extrabold text-teal-900">
                        {exam.final_grade.toFixed(2)}
                      </p>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center gap-4 text-xs text-slate-600">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5 text-slate-400" />
                      {exam.exam_date || "Data não informada"}
                    </span>
                    <span>{exam.stations_count} estação(ões)</span>
                    {exam.student_status === "ABSENT" && (
                      <span className="rounded-full bg-red-50 px-2 py-0.5 font-semibold text-red-700">
                        Ausente
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-end border-t border-slate-100 pt-3 text-xs font-semibold text-teal-700">
                  Ver boletim e feedback detalhado
                  <ChevronRight className="ml-1 h-4 w-4" />
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </AppLayout>
  );
}
