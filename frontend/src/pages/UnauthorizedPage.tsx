import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { getHomeRouteForRole, useAuth } from "../contexts/AuthContext";

export function UnauthorizedPage() {
  const { user } = useAuth();
  const home = user ? getHomeRouteForRole(user.role) : "/login";

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-600">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <h1 className="text-xl font-bold text-slate-900">Acesso não autorizado</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seu perfil atual não possui permissão para visualizar esta página.
        </p>
        <Link
          to={home}
          className="mt-6 inline-block rounded-lg bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800"
        >
          Voltar para meu painel
        </Link>
      </div>
    </div>
  );
}
