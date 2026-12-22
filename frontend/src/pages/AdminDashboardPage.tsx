import { useEffect, useState } from "react";
import { ShieldCheck, Users, ClipboardList } from "lucide-react";
import { authApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";

export function AdminDashboardPage() {
  const [apiStatus, setApiStatus] = useState<string>("Verificando...");

  useEffect(() => {
    authApi
      .checkAccess("/access/admin-check")
      .then((res) => setApiStatus(`Autorizado (${res.role} — ${res.user})`))
      .catch(() => setApiStatus("Erro ao validar permissão administrativa"));
  }, []);

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800">
                <ShieldCheck className="h-3.5 w-3.5" />
                Fase 1 Concluída — Autenticação & RBAC Ativos
              </span>
              <h1 className="mt-2 text-2xl font-bold text-slate-900">
                Painel Administrativo — FAMED/UFPA
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                Verificação da API protegida: <strong className="text-slate-800">{apiStatus}</strong>
              </p>
            </div>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-indigo-50 p-2.5 text-indigo-700">
                <Users className="h-5 w-5" />
              </div>
              <div>
                <h2 className="font-semibold text-slate-900">Cadastro em Lote (Fase 2)</h2>
                <p className="text-xs text-slate-500">Importação Excel/CSV sem duplicidade</p>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-600">
              Na próxima fase, você poderá importar professores e turmas inteiras com reaproveitamento
              automático por matrícula ou e-mail institucional.
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-teal-50 p-2.5 text-teal-700">
                <ClipboardList className="h-5 w-5" />
              </div>
              <div>
                <h2 className="font-semibold text-slate-900">Acompanhamento Institucional (Fase 7)</h2>
                <p className="text-xs text-slate-500">Relatórios Direção e NDE</p>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-600">
              Aqui serão exibidos os históricos de OSCEs por período letivo, disciplina e
              competências avaliadas.
            </p>
          </div>
        </div>
      </div>
    </AppLayout>
  );
}
