import { useCallback, useEffect, useState, type FormEvent } from "react";
import { BarChart3, Pencil, Plus, Search, ShieldCheck, UserPlus, Users } from "lucide-react";
import { ApiError, usersApi } from "../api/client";
import { AppLayout } from "../components/AppLayout";
import { InstitutionalReportsPanel } from "../components/InstitutionalReportsPanel";
import { UserImportPanel } from "../components/UserImportPanel";
import type { User, UserRole } from "../types/auth";

const ROLE_LABELS: Record<UserRole, string> = {
  ADMIN: "Administrador",
  PROFESSOR: "Professor",
  STUDENT: "Estudante",
};

export function AdminDashboardPage() {
  const [adminTab, setAdminTab] = useState<"users" | "reports">("users");
  const [users, setUsers] = useState<User[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<UserRole | "">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showImport, setShowImport] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);

  const [formName, setFormName] = useState("");
  const [formEmail, setFormEmail] = useState("");
  const [formReg, setFormReg] = useState("");
  const [formRole, setFormRole] = useState<UserRole>("STUDENT");
  const [formActive, setFormActive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await usersApi.list({ search: search.trim(), role: roleFilter, limit: 200 });
      setUsers(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar usuários.");
    } finally {
      setLoading(false);
    }
  }, [search, roleFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadUsers();
    }, 250);
    return () => window.clearTimeout(timer);
  }, [loadUsers]);

  const openCreateModal = () => {
    setFormName("");
    setFormEmail("");
    setFormReg("");
    setFormRole("PROFESSOR");
    setFormActive(true);
    setModalError(null);
    setShowCreateModal(true);
  };

  const openEditModal = (u: User) => {
    setFormName(u.name);
    setFormEmail(u.email);
    setFormReg(u.registration_number || "");
    setFormRole(u.role);
    setFormActive(u.is_active);
    setModalError(null);
    setEditingUser(u);
  };

  const handleSaveUser = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setModalError(null);
    try {
      if (editingUser) {
        await usersApi.update(editingUser.id, {
          name: formName.trim(),
          registration_number: formReg.trim() || null,
          role: formRole,
          is_active: formActive,
        });
        setEditingUser(null);
      } else {
        await usersApi.create({
          name: formName.trim(),
          email: formEmail.trim(),
          registration_number: formReg.trim() || null,
          role: formRole,
          is_active: formActive,
        });
        setShowCreateModal(false);
      }
      await loadUsers();
    } catch (err) {
      setModalError(err instanceof ApiError ? err.message : "Erro ao salvar usuário.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800">
              <ShieldCheck className="h-3.5 w-3.5" />
              Gestão Institucional — FAMED/UFPA
            </span>
            <h1 className="mt-2 text-2xl font-bold text-slate-900">
              {adminTab === "users"
                ? `Usuários Autorizados (${total})`
                : "Relatórios Pedagógicos — Direção / NDE"}
            </h1>
            <p className="mt-0.5 text-sm text-slate-600">
              {adminTab === "users"
                ? "Cadastre professores e turmas em lote sem duplicidade. Usuários com mesmo e-mail ou matrícula são reaproveitados automaticamente."
                : "Acompanhe médias, aproveitamento por grande área e competência e dificuldades recorrentes."}
            </p>
          </div>

          {adminTab === "users" && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setShowImport((prev) => !prev)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-teal-700 px-4 py-2 text-sm font-semibold text-teal-800 transition hover:bg-teal-50"
              >
                <Users className="h-4 w-4" />
                {showImport ? "Ocultar Importação" : "Importar em Lote (.xlsx/.csv)"}
              </button>
              <button
                type="button"
                onClick={openCreateModal}
                className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-teal-800"
              >
                <UserPlus className="h-4 w-4" />
                Novo Usuário
              </button>
            </div>
          )}
        </div>

        <div className="flex gap-2 rounded-xl border border-slate-200 bg-white p-2 shadow-sm">
          <button
            type="button"
            onClick={() => setAdminTab("users")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium ${
              adminTab === "users"
                ? "bg-teal-700 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <Users className="h-4 w-4" />
            Usuários Autorizados
          </button>
          <button
            type="button"
            onClick={() => setAdminTab("reports")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium ${
              adminTab === "reports"
                ? "bg-teal-700 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <BarChart3 className="h-4 w-4" />
            Relatórios Direção / NDE
          </button>
        </div>

        {adminTab === "reports" ? (
          <InstitutionalReportsPanel />
        ) : (
          <>
            {showImport && (
              <UserImportPanel
                title="Importação em Lote de Professores e Estudantes"
                subtitle="Envie uma planilha Excel ou CSV com as colunas Nome, Email, Matricula e (opcionalmente) Perfil."
                allowDefaultRolePicker
                onImport={(file, defaultRole, dryRun) =>
                  usersApi.importBatch(file, defaultRole, dryRun)
                }
                onSuccess={loadUsers}
              />
            )}

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="relative min-w-[240px] flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar por nome, e-mail ou matrícula..."
                className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-teal-600"
              />
            </div>

            <select
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value as UserRole | "")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-600"
            >
              <option value="">Todos os perfis</option>
              <option value="ADMIN">Administradores</option>
              <option value="PROFESSOR">Professores</option>
              <option value="STUDENT">Estudantes</option>
            </select>
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2.5 pr-4 font-semibold">Nome</th>
                  <th className="py-2.5 pr-4 font-semibold">E-mail</th>
                  <th className="py-2.5 pr-4 font-semibold">Matrícula / SIAPE</th>
                  <th className="py-2.5 pr-4 font-semibold">Perfil</th>
                  <th className="py-2.5 pr-4 font-semibold">Status</th>
                  <th className="py-2.5 text-right font-semibold">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-500">
                      Carregando usuários...
                    </td>
                  </tr>
                ) : users.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-500">
                      Nenhum usuário encontrado para o filtro atual.
                    </td>
                  </tr>
                ) : (
                  users.map((u) => (
                    <tr key={u.id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 pr-4 font-medium text-slate-900">{u.name}</td>
                      <td className="py-2.5 pr-4 text-slate-600">{u.email}</td>
                      <td className="py-2.5 pr-4 text-slate-600">
                        {u.registration_number || "—"}
                      </td>
                      <td className="py-2.5 pr-4">
                        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                          {ROLE_LABELS[u.role]}
                        </span>
                      </td>
                      <td className="py-2.5 pr-4">
                        <span
                          className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                            u.is_active
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-red-50 text-red-700"
                          }`}
                        >
                          {u.is_active ? "Ativo" : "Inativo"}
                        </span>
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => openEditModal(u)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Pencil className="h-3 w-3" />
                          Editar
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
          </>
        )}
      </div>

      {(showCreateModal || editingUser) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-slate-900">
              {editingUser ? "Editar Usuário" : "Novo Usuário"}
            </h2>
            <form onSubmit={handleSaveUser} className="mt-4 space-y-3.5">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Nome completo
                </label>
                <input
                  type="text"
                  required
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  E-mail institucional
                </label>
                <input
                  type="email"
                  required
                  disabled={Boolean(editingUser)}
                  value={formEmail}
                  onChange={(e) => setFormEmail(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600 disabled:bg-slate-100"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Matrícula / SIAPE
                  </label>
                  <input
                    type="text"
                    value={formReg}
                    onChange={(e) => setFormReg(e.target.value)}
                    placeholder="Opcional"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Perfil</label>
                  <select
                    value={formRole}
                    onChange={(e) => setFormRole(e.target.value as UserRole)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-600"
                  >
                    <option value="STUDENT">Estudante</option>
                    <option value="PROFESSOR">Professor</option>
                    <option value="ADMIN">Administrador</option>
                  </select>
                </div>
              </div>

              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={formActive}
                  onChange={(e) => setFormActive(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-teal-700"
                />
                Usuário ativo (autorizado a entrar na plataforma)
              </label>

              {modalError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {modalError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setShowCreateModal(false);
                    setEditingUser(null);
                  }}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  <Plus className="h-4 w-4" />
                  {saving ? "Salvando..." : "Salvar"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppLayout>
  );
}
