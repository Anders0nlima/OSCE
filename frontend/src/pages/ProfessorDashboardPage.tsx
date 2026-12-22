import { useEffect, useState } from "react";
import { Stethoscope, Smartphone } from "lucide-react";
import { authApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";

export function ProfessorDashboardPage() {
  const [apiStatus, setApiStatus] = useState<string>("Verificando...");

  useEffect(() => {
    authApi
      .checkAccess("/access/professor-check")
      .then((res) => setApiStatus(`Autorizado (${res.role} — ${res.user})`))
      .catch(() => setApiStatus("Erro ao validar acesso docente"));
  }, []);

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="text-2xl font-bold text-slate-900">Painel do Professor / Avaliador</h1>
          <p className="mt-1 text-sm text-slate-600">
            Verificação de acesso docente: <strong className="text-slate-800">{apiStatus}</strong>
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-teal-50 p-2.5 text-teal-700">
                <Stethoscope className="h-5 w-5" />
              </div>
              <div>
                <h2 className="font-semibold text-slate-900">Esteira de Montagem (Fases 2 e 3)</h2>
                <p className="text-xs text-slate-500">Desktop</p>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-600">
              Criação de avaliações por turno, vinculação da turma e construtor de estações e
              checklists com penalidades, tetos e regras eliminatórias.
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-700">
                <Smartphone className="h-5 w-5" />
              </div>
              <div>
                <h2 className="font-semibold text-slate-900">Aplicação Offline-First (Fase 4)</h2>
                <p className="text-xs text-slate-500">Celular PWA</p>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-600">
              Busca instantânea offline de alunos por nome ou matrícula e preenchimento de checklists
              por toques rápidos em sala.
            </p>
          </div>
        </div>
      </div>
    </AppLayout>
  );
}
