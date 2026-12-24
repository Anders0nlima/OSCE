import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, MessageSquareText, MinusCircle, XCircle } from "lucide-react";
import { ApiError, studentPortalApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import type { StudentExamBulletin } from "../types/osce";

export function StudentExamDetailPage() {
  const { examId: examIdStr } = useParams<{ examId: string }>();
  const examId = Number(examIdStr);

  const [bulletin, setBulletin] = useState<StudentExamBulletin | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    studentPortalApi
      .getBulletin(examId)
      .then(setBulletin)
      .catch((err) =>
        setError(
          err instanceof ApiError ? err.message : "Não foi possível carregar este boletim."
        )
      )
      .finally(() => setLoading(false));
  }, [examId]);

  return (
    <AppLayout>
      <div className="space-y-5">
        <div className="flex items-center gap-3">
          <Link
            to="/estudante"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Minhas Avaliações
          </Link>
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Carregando boletim detalhado...
          </div>
        ) : (
          bulletin && (
            <>
              {/* Resumo Geral */}
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div>
                  <span className="text-xs font-semibold uppercase text-teal-700">
                    {bulletin.discipline} · {bulletin.academic_term}
                  </span>
                  <h1 className="mt-1 text-2xl font-bold text-slate-900">{bulletin.title}</h1>
                  <p className="mt-1 text-xs text-slate-500">
                    Somatório das estações: <strong>{bulletin.total_score.toFixed(2)}</strong> ·{" "}
                    {bulletin.stations_count} estação(ões)
                  </p>
                </div>

                <div className="rounded-2xl bg-teal-700 px-6 py-3 text-center text-white shadow-sm">
                  <p className="text-[11px] font-semibold uppercase text-teal-100">Nota Final</p>
                  <p className="text-3xl font-extrabold">{bulletin.final_grade.toFixed(2)}</p>
                </div>
              </div>

              {/* Estacoes e espelho dos checklists */}
              <div className="space-y-5">
                {bulletin.stations.map((st) => (
                  <div
                    key={st.station_id}
                    className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-3">
                      <div>
                        <span className="text-xs font-bold uppercase text-teal-700">
                          Estação {st.station_number}
                          {st.major_area ? ` · ${st.major_area}` : ""}
                          {st.competency ? ` · ${st.competency}` : ""}
                        </span>
                        <h2 className="mt-0.5 text-lg font-bold text-slate-900">{st.title}</h2>
                        {st.clinical_case && (
                          <p className="text-xs text-slate-500">Caso: {st.clinical_case}</p>
                        )}
                      </div>

                      <div className="text-right">
                        <span
                          className={`inline-block rounded-xl px-3.5 py-1.5 text-sm font-bold ${
                            st.eliminated
                              ? "bg-red-100 text-red-800"
                              : st.evaluated
                                ? "bg-teal-50 text-teal-900"
                                : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {st.evaluated
                            ? `${st.final_score.toFixed(2)} / ${st.max_score.toFixed(2)} pts`
                            : "Não avaliada"}
                        </span>
                        {st.eliminated && (
                          <p className="mt-1 text-[11px] font-semibold text-red-700">
                            Critério eliminatório acionado
                          </p>
                        )}
                      </div>
                    </div>

                    {st.student_feedback && (
                      <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5 text-sm text-indigo-950">
                        <MessageSquareText className="mt-0.5 h-4 w-4 shrink-0 text-indigo-700" />
                        <div>
                          <p className="text-xs font-bold uppercase text-indigo-800">
                            Observação Formativa do Avaliador
                          </p>
                          <p className="mt-0.5 whitespace-pre-wrap">{st.student_feedback}</p>
                        </div>
                      </div>
                    )}

                    <div className="mt-4 space-y-4">
                      {st.blocks.map((blk) => (
                        <div key={blk.block_id} className="space-y-2">
                          <div className="flex items-center justify-between">
                            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600">
                              {blk.title}
                            </h3>
                            {blk.max_score !== null && (
                              <span className="text-[11px] text-slate-500">
                                Teto do bloco: {blk.max_score.toFixed(2)}
                              </span>
                            )}
                          </div>

                          <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                            {blk.items.map((item) => {
                              const achievedFull =
                                !item.is_annulled &&
                                item.selected_points >= item.expected_points &&
                                item.selected_option_id !== null;
                              const achievedPartial =
                                !item.is_annulled &&
                                item.selected_points > 0 &&
                                item.selected_points < item.expected_points;

                              return (
                                <div
                                  key={item.item_id}
                                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                                >
                                  <div className="min-w-[220px] flex-1">
                                    <p className="font-medium text-slate-900">{item.prompt}</p>
                                    {item.description && (
                                      <p className="text-xs text-slate-500">{item.description}</p>
                                    )}
                                    <p className="mt-1 text-xs text-slate-500">
                                      Esperado:{" "}
                                      <strong className="text-slate-700">
                                        {item.expected_label} ({item.expected_points})
                                      </strong>
                                    </p>
                                  </div>

                                  <div className="flex items-center gap-2">
                                    {item.is_annulled ? (
                                      <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
                                        <MinusCircle className="h-3.5 w-3.5" />
                                        Item anulado
                                      </span>
                                    ) : achievedFull ? (
                                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-800">
                                        <CheckCircle2 className="h-3.5 w-3.5" />
                                        {item.selected_label} ({item.selected_points})
                                      </span>
                                    ) : achievedPartial ? (
                                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">
                                        <MinusCircle className="h-3.5 w-3.5" />
                                        {item.selected_label} ({item.selected_points})
                                      </span>
                                    ) : (
                                      <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-3 py-1 text-xs font-bold text-red-700">
                                        <XCircle className="h-3.5 w-3.5" />
                                        {item.selected_label} ({item.selected_points})
                                      </span>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )
        )}
      </div>
    </AppLayout>
  );
}
