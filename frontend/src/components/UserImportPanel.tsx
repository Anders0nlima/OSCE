import { useState, type ChangeEvent } from "react";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Upload, XCircle } from "lucide-react";
import { ApiError, usersApi } from "../api/client";
import type { UserRole } from "../types/auth";
import type { UserImportResult } from "../types/osce";

interface UserImportPanelProps {
  title: string;
  subtitle: string;
  allowDefaultRolePicker?: boolean;
  onImport: (file: File, defaultRole: UserRole, dryRun: boolean) => Promise<UserImportResult>;
  onSuccess?: () => void;
}

export function UserImportPanel({
  title,
  subtitle,
  allowDefaultRolePicker = false,
  onImport,
  onSuccess,
}: UserImportPanelProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [defaultRole, setDefaultRole] = useState<UserRole>("STUDENT");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<UserImportResult | null>(null);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    setSelectedFile(file);
    setResult(null);
    setError(null);
  };

  const runImport = async (dryRun: boolean) => {
    if (!selectedFile) return;
    setLoading(true);
    setError(null);
    try {
      const res = await onImport(selectedFile, defaultRole, dryRun);
      setResult(res);
      if (!dryRun) {
        onSuccess?.();
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao processar a planilha.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <FileSpreadsheet className="h-5 w-5 text-teal-700" />
            {title}
          </h3>
          <p className="mt-0.5 text-sm text-slate-600">{subtitle}</p>
        </div>

        <button
          type="button"
          onClick={() => usersApi.downloadTemplate()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
        >
          <Download className="h-3.5 w-3.5" />
          Baixar Modelo (.xlsx)
        </button>
      </div>

      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div className="min-w-[240px] flex-1">
          <label className="mb-1 block text-xs font-medium text-slate-700">
            Arquivo (.xlsx ou .csv)
          </label>
          <input
            type="file"
            accept=".xlsx,.xlsm,.csv"
            onChange={handleFileChange}
            className="block w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-teal-700 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-white hover:file:bg-teal-800"
          />
        </div>

        {allowDefaultRolePicker && (
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Perfil padrão (se omitido)
            </label>
            <select
              value={defaultRole}
              onChange={(e) => setDefaultRole(e.target.value as UserRole)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-teal-600"
            >
              <option value="STUDENT">Estudante</option>
              <option value="PROFESSOR">Professor</option>
              <option value="ADMIN">Administrador</option>
            </select>
          </div>
        )}

        <div className="flex gap-2">
          <button
            type="button"
            disabled={!selectedFile || loading}
            onClick={() => runImport(true)}
            className="rounded-lg border border-teal-700 px-3.5 py-2 text-sm font-medium text-teal-800 transition hover:bg-teal-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Pré-validar
          </button>
          <button
            type="button"
            disabled={!selectedFile || loading}
            onClick={() => runImport(false)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Upload className="h-4 w-4" />
            {loading ? "Processando..." : "Importar"}
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-4 space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900">
              <CheckCircle2 className="h-4 w-4 text-teal-700" />
              {result.dry_run
                ? "Resultado da Pré-validação (nada foi salvo ainda)"
                : "Importação concluída"}
            </span>
            <span className="text-xs text-slate-500">
              {result.total_rows} linha(s) lida(s) · {result.valid_rows} válida(s)
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            <div className="rounded-lg bg-white p-2.5 text-center shadow-sm">
              <p className="text-lg font-bold text-teal-700">{result.created_count}</p>
              <p className="text-[11px] text-slate-500">Novos</p>
            </div>
            <div className="rounded-lg bg-white p-2.5 text-center shadow-sm">
              <p className="text-lg font-bold text-indigo-700">{result.reused_count}</p>
              <p className="text-[11px] text-slate-500">Reaproveitados</p>
            </div>
            {result.enrolled_count > 0 && (
              <div className="rounded-lg bg-white p-2.5 text-center shadow-sm">
                <p className="text-lg font-bold text-emerald-700">{result.enrolled_count}</p>
                <p className="text-[11px] text-slate-500">Inscritos na prova</p>
              </div>
            )}
            <div className="rounded-lg bg-white p-2.5 text-center shadow-sm">
              <p className="text-lg font-bold text-amber-600">{result.warning_count}</p>
              <p className="text-[11px] text-slate-500">Avisos</p>
            </div>
            <div className="rounded-lg bg-white p-2.5 text-center shadow-sm">
              <p className="text-lg font-bold text-red-600">{result.error_count}</p>
              <p className="text-[11px] text-slate-500">Erros</p>
            </div>
          </div>

          {result.issues.length > 0 && (
            <div className="max-h-48 space-y-1.5 overflow-y-auto rounded-lg border border-slate-200 bg-white p-3">
              {result.issues.map((issue, idx) => (
                <div
                  key={`${issue.row_number}-${idx}`}
                  className={`flex items-start gap-2 text-xs ${
                    issue.severity === "error" ? "text-red-700" : "text-amber-700"
                  }`}
                >
                  {issue.severity === "error" ? (
                    <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  ) : (
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  )}
                  <span>
                    <strong>Linha {issue.row_number}:</strong> {issue.message}{" "}
                    {issue.name ? `(${issue.name})` : ""}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
