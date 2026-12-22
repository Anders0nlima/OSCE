import { useEffect, useState } from "react";
import { GraduationCap } from "lucide-react";
import { authApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";

export function StudentDashboardPage() {
  const [apiStatus, setApiStatus] = useState<string>("Verificando...");

  useEffect(() => {
    authApi
      .checkAccess("/access/student-check")
      .then((res) => setApiStatus(`Autorizado (${res.role} — ${res.user})`))
      .catch(() => setApiStatus("Erro ao validar acesso discente"));
  }, []);

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-amber-50 p-2.5 text-amber-700">
              <GraduationCap className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-900">Portal do Estudante</h1>
              <p className="text-sm text-slate-600">
                Verificação de acesso: <strong className="text-slate-800">{apiStatus}</strong>
              </p>
            </div>
          </div>
          <p className="mt-4 text-sm text-slate-600">
            Assim que os professores liberarem os resultados de um OSCE (Fase 6), você visualizará
            aqui sua Nota Final, notas por estação, espelho completo do checklist e observações
            formativas.
          </p>
        </div>
      </div>
    </AppLayout>
  );
}
