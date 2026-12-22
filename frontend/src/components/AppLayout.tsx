import type { ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { LogOut, ShieldCheck, Stethoscope, GraduationCap, Smartphone } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import type { UserRole } from "../types/auth";

const ROLE_LABELS: Record<UserRole, { label: string; badgeClass: string }> = {
  ADMIN: { label: "Administrador", badgeClass: "bg-indigo-100 text-indigo-800" },
  PROFESSOR: { label: "Professor", badgeClass: "bg-teal-100 text-teal-800" },
  STUDENT: { label: "Estudante", badgeClass: "bg-amber-100 text-amber-800" },
};

export function AppLayout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  if (!user) return null;

  const roleMeta = ROLE_LABELS[user.role];

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const navItems = [
    ...(user.role === "ADMIN"
      ? [{ to: "/admin", label: "Administração", icon: ShieldCheck }]
      : []),
    ...(user.role === "ADMIN" || user.role === "PROFESSOR"
      ? [
          { to: "/professor", label: "Painel Docente", icon: Stethoscope },
          { to: "/avaliar", label: "Aplicar Prova", icon: Smartphone },
        ]
      : []),
    ...(user.role === "STUDENT" || user.role === "ADMIN"
      ? [{ to: "/estudante", label: "Portal do Estudante", icon: GraduationCap }]
      : []),
  ];

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-700 text-sm font-bold text-white">
              OS
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight text-slate-900">
                OSCE FAMED-UFPA
              </p>
              <p className="text-xs text-slate-500">Plataforma de Avaliação Clínica</p>
            </div>
          </div>

          <nav className="hidden items-center gap-1 md:flex">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = location.pathname.startsWith(item.to);
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    active
                      ? "bg-teal-50 text-teal-800"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-medium leading-tight text-slate-900">{user.name}</p>
              <p className="text-xs text-slate-500">{user.email}</p>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${roleMeta.badgeClass}`}
            >
              {roleMeta.label}
            </span>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sair
            </button>
          </div>
        </div>

        {navItems.length > 1 && (
          <div className="flex gap-1 overflow-x-auto border-t border-slate-100 px-4 py-2 md:hidden">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = location.pathname.startsWith(item.to);
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                    active ? "bg-teal-50 text-teal-800" : "text-slate-600"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </Link>
              );
            })}
          </div>
        )}
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
}
