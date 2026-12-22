import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, KeyRound, Mail, ShieldCheck } from "lucide-react";
import { ApiError, authApi } from "../api/client";
import { getHomeRouteForRole, useAuth } from "../contexts/AuthContext";

export function LoginPage() {
  const { user, loginWithTokens } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [expiresMinutes, setExpiresMinutes] = useState(10);
  const [cooldown, setCooldown] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

  if (user) {
    return <Navigate to={getHomeRouteForRole(user.role)} replace />;
  }

  const handleRequestCode = async (e?: FormEvent) => {
    e?.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);
    try {
      const resp = await authApi.requestCode(email.trim());
      setExpiresMinutes(resp.expires_in_minutes);
      setStep("code");
      setCooldown(30);
      setInfo(resp.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao solicitar código.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyCode = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const data = await authApi.verifyCode(email.trim(), code.trim());
      loginWithTokens(data);
      navigate(getHomeRouteForRole(data.user.role), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao validar código.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-center bg-gradient-to-br from-slate-100 via-teal-50/40 to-slate-100 px-4 py-10">
      <div className="mx-auto w-full max-w-md">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-teal-700 text-lg font-bold text-white shadow-sm">
            OS
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Plataforma OSCE
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Faculdade de Medicina — FAMED / UFPA
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          {step === "email" ? (
            <form onSubmit={handleRequestCode} className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Entrar sem senha</h2>
                <p className="mt-1 text-sm text-slate-600">
                  Informe seu e-mail institucional cadastrado para receber um código temporário de
                  6 dígitos.
                </p>
              </div>

              <div>
                <label
                  htmlFor="email"
                  className="mb-1.5 block text-sm font-medium text-slate-700"
                >
                  E-mail institucional
                </label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id="email"
                    type="email"
                    required
                    autoFocus
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="nome@ufpa.br"
                    className="w-full rounded-lg border border-slate-300 py-2.5 pl-10 pr-3 text-sm text-slate-900 outline-none transition focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                  />
                </div>
              </div>

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading || !email.trim()}
                className="w-full rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? "Enviando código..." : "Enviar código de acesso"}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyCode} className="space-y-4">
              <button
                type="button"
                onClick={() => {
                  setStep("email");
                  setCode("");
                  setError(null);
                  setInfo(null);
                }}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Alterar e-mail ({email})
              </button>

              <div>
                <h2 className="text-lg font-semibold text-slate-900">Digite o código</h2>
                <p className="mt-1 text-sm text-slate-600">
                  Enviamos um código de 6 dígitos para <strong>{email}</strong> (válido por{" "}
                  {expiresMinutes} min).
                </p>
              </div>

              {info && (
                <div className="rounded-lg border border-teal-200 bg-teal-50 px-3.5 py-2.5 text-sm text-teal-800">
                  {info}
                </div>
              )}

              <div>
                <label
                  htmlFor="otp-code"
                  className="mb-1.5 block text-sm font-medium text-slate-700"
                >
                  Código de 6 dígitos
                </label>
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id="otp-code"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    required
                    autoFocus
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="000000"
                    className="w-full rounded-lg border border-slate-300 py-2.5 pl-10 pr-3 text-center text-lg font-bold tracking-[0.4em] text-slate-900 outline-none transition focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                  />
                </div>
              </div>

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading || code.length !== 6}
                className="w-full rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? "Validando..." : "Confirmar e entrar"}
              </button>

              <div className="text-center">
                <button
                  type="button"
                  disabled={cooldown > 0 || loading}
                  onClick={() => handleRequestCode()}
                  className="text-xs font-medium text-teal-700 hover:underline disabled:cursor-not-allowed disabled:text-slate-400"
                >
                  {cooldown > 0
                    ? `Reenviar código em ${cooldown}s`
                    : "Não recebeu? Reenviar código"}
                </button>
              </div>
            </form>
          )}

          <div className="mt-6 flex items-center gap-2 border-t border-slate-100 pt-4 text-xs text-slate-500">
            <ShieldCheck className="h-4 w-4 shrink-0 text-teal-600" />
            <span>Acesso restrito a docentes, discentes e direção autorizados da FAMED.</span>
          </div>
        </div>
      </div>
    </div>
  );
}
