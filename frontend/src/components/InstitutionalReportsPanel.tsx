import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, Download, ExternalLink, Search } from "lucide-react";
import { ApiError, institutionalApi } from "../api/client";
import type { InstitutionalOverviewResponse } from "../types/osce";

export function InstitutionalReportsPanel() {
  const [term, setTerm] = useState("");
  const [discipline, setDiscipline] = useState("");
  const [data, setData] = useState<InstitutionalOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await institutionalApi.getOverview({
        academic_term: term.trim() || undefined,
        discipline: discipline.trim() || undefined,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar relatórios NDE.");
    } finally {
      setLoading(false);
    }
  }, [term, discipline]);

  useEffect(() => {
    const timer = window.setTimeout(loadData, 250);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  return (
    <div className="space-y-6">
      {/* Filtros e Exportacao */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={term}
              onChange={(e) => setTerm(e.target.value)}
              placeholder="Período (ex: 2026.1)"
              className="rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-teal-600"
            />
          </div>
          <input
            type="text"
            value={discipline}
            onChange={(e) => setDiscipline(e.target.value)}
            placeholder="Disciplina (ex: MD11)"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
          />
        </div>

        <button
          type="button"
          onClick={() =>
            institutionalApi.downloadReportExcel({
              academic_term: term.trim() || undefined,
              discipline: discipline.trim() || undefined,
            })
          }
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800"
        >
          <Download className="h-4 w-4" />
          Exportar Relatório NDE (.xlsx)
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading || !data ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          Consolidando indicadores institucionais...
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs text-slate-500">Total de OSCEs</p>
              <p className="text-2xl font-bold text-slate-900">{data.total_exams}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs text-slate-500">Resultados Publicados</p>
              <p className="text-2xl font-bold text-teal-700">{data.published_exams}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs text-slate-500">Fichas Avaliadas</p>
              <p className="text-2xl font-bold text-indigo-700">{data.total_evaluations}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs text-slate-500">Média Institucional</p>
              <p className="text-2xl font-bold text-slate-900">
                {data.average_final_grade.toFixed(2)}
              </p>
            </div>
          </div>

          <div className="grid gap-5 md:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase text-slate-700">
                <BarChart3 className="h-4 w-4 text-teal-700" />
                Aproveitamento por Grande Área
              </h3>
              {data.by_major_area.length === 0 ? (
                <p className="text-xs text-slate-500">Sem dados avaliados suficientes.</p>
              ) : (
                <div className="space-y-3">
                  {data.by_major_area.map((m) => (
                    <div key={m.label}>
                      <div className="mb-1 flex justify-between text-xs font-medium">
                        <span className="text-slate-800">{m.label}</span>
                        <span className="font-bold text-teal-800">
                          {m.average_percentage.toFixed(1)}% ({m.evaluations_count} aval.)
                        </span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-teal-600"
                          style={{ width: `${Math.min(100, m.average_percentage)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase text-slate-700">
                <BarChart3 className="h-4 w-4 text-indigo-700" />
                Aproveitamento por Competência
              </h3>
              {data.by_competency.length === 0 ? (
                <p className="text-xs text-slate-500">Sem dados avaliados suficientes.</p>
              ) : (
                <div className="space-y-3">
                  {data.by_competency.map((m) => (
                    <div key={m.label}>
                      <div className="mb-1 flex justify-between text-xs font-medium">
                        <span className="text-slate-800">{m.label}</span>
                        <span className="font-bold text-indigo-800">
                          {m.average_percentage.toFixed(1)}% ({m.evaluations_count} aval.)
                        </span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-indigo-600"
                          style={{ width: `${Math.min(100, m.average_percentage)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold uppercase text-slate-700">
              Quesitos com Maior Dificuldade Recorrente
            </h3>
            {data.difficult_items.length === 0 ? (
              <p className="text-xs text-slate-500">Nenhuma avaliação registrada ainda.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3 font-semibold">Disciplina</th>
                      <th className="py-2 pr-3 font-semibold">Estação</th>
                      <th className="py-2 pr-3 font-semibold">Quesito</th>
                      <th className="py-2 pr-3 text-right font-semibold">Avaliações</th>
                      <th className="py-2 text-right font-semibold">Aproveitamento</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.difficult_items.map((it, idx) => (
                      <tr key={`${it.station_id}-${idx}`}>
                        <td className="py-2 pr-3 font-medium text-slate-700">
                          {it.discipline} ({it.academic_term})
                        </td>
                        <td className="py-2 pr-3 text-slate-600">{it.station_title}</td>
                        <td className="py-2 pr-3 font-medium text-slate-900">{it.prompt}</td>
                        <td className="py-2 pr-3 text-right text-slate-600">
                          {it.evaluations_count}
                        </td>
                        <td className="py-2 text-right font-bold text-red-700">
                          {it.average_percentage.toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold uppercase text-slate-700">
              Histórico de Avaliações Realizadas
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3 font-semibold">OSCE</th>
                    <th className="py-2 pr-3 font-semibold">Período / Disciplina</th>
                    <th className="py-2 pr-3 font-semibold">Status</th>
                    <th className="py-2 pr-3 text-right font-semibold">Estações</th>
                    <th className="py-2 pr-3 text-right font-semibold">Avaliados</th>
                    <th className="py-2 pr-3 text-right font-semibold">Média</th>
                    <th className="py-2 text-right font-semibold">Ação</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.exams.map((ex) => (
                    <tr key={ex.exam_id}>
                      <td className="py-2.5 pr-3 font-semibold text-slate-900">{ex.title}</td>
                      <td className="py-2.5 pr-3 text-slate-600">
                        {ex.academic_term} · {ex.discipline} ({ex.shift})
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 font-semibold text-slate-700">
                          {ex.status}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-right">{ex.stations_count}</td>
                      <td className="py-2.5 pr-3 text-right">
                        {ex.evaluated_students_count} / {ex.students_count}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-bold text-teal-800">
                        {ex.average_final_grade.toFixed(2)}
                      </td>
                      <td className="py-2.5 text-right">
                        <Link
                          to={`/professor/osce/${ex.exam_id}/conferencia`}
                          className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline"
                        >
                          Conferir
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
