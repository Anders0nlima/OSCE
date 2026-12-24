import { useState } from "react";
import { Accessibility, ExternalLink, Printer, X } from "lucide-react";
import { ApiError, conferenceApi } from "../api/client";

interface PrintKitModalProps {
  examId: number;
  examTitle: string;
  discipline: string;
  onClose: () => void;
}

const ALL_SECTIONS = [
  { id: "doors", label: "Comandos de Porta" },
  { id: "desks", label: "Comandos de Mesa" },
  { id: "actors", label: "Roteiros dos Pacientes-Atores" },
  { id: "examiners", label: "Orientações aos Examinadores" },
  { id: "materials", label: "Mapa de Materiais por Sala" },
  { id: "attachments", label: "Exames e Anexos Complementares" },
  { id: "checklists", label: "Checklists em Papel (Plano B)" },
];

export function PrintKitModal({ examId, examTitle, discipline, onClose }: PrintKitModalProps) {
  const [selected, setSelected] = useState<string[]>(ALL_SECTIONS.map((s) => s.id));
  const [largeFont, setLargeFont] = useState(false);
  const [loading, setLoading] = useState<"pdf" | "html" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const toggleSection = (id: string) => {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleGenerate = async (format: "pdf" | "html") => {
    if (selected.length === 0) {
      setError("Selecione pelo menos um tipo de material.");
      return;
    }
    setError(null);
    setLoading(format);
    try {
      await conferenceApi.downloadPrintKit(
        examId,
        {
          sections: selected.length === ALL_SECTIONS.length ? ["all"] : selected,
          largeFont,
          format,
        },
        discipline.toLowerCase()
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao gerar Kit de Impressão.");
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
        <div className="mb-4 flex items-center justify-between border-b border-slate-200 pb-3">
          <div>
            <h3 className="flex items-center gap-2 text-lg font-bold text-slate-900">
              <Printer className="h-5 w-5 text-teal-700" />
              Gerar Materiais para Impressão
            </h3>
            <p className="text-xs text-slate-500">{examTitle}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
              Selecione os blocos do kit
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {ALL_SECTIONS.map((sec) => (
                <label
                  key={sec.id}
                  className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-100"
                >
                  <input
                    type="checkbox"
                    checked={selected.includes(sec.id)}
                    onChange={() => toggleSection(sec.id)}
                    className="h-4 w-4 rounded border-slate-300 text-teal-700"
                  />
                  <span>{sec.label}</span>
                </label>
              ))}
            </div>
          </div>

          <label className="flex cursor-pointer items-center justify-between rounded-xl border border-indigo-200 bg-indigo-50/60 p-3.5">
            <div className="flex items-center gap-2.5">
              <Accessibility className="h-5 w-5 text-indigo-700" />
              <div>
                <p className="text-sm font-semibold text-indigo-950">
                  Acessibilidade: Fonte Ampliada
                </p>
                <p className="text-xs text-indigo-800">
                  Aumenta o tamanho do texto e espaçamento nos cartazes de porta e roteiros.
                </p>
              </div>
            </div>
            <input
              type="checkbox"
              checked={largeFont}
              onChange={(e) => setLargeFont(e.target.checked)}
              className="h-4 w-4 rounded border-indigo-300 text-indigo-700"
            />
          </label>

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
            <button
              type="button"
              disabled={loading !== null}
              onClick={() => handleGenerate("html")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              {loading === "html" ? "Abrindo..." : "Pré-visualizar (HTML)"}
            </button>
            <button
              type="button"
              disabled={loading !== null}
              onClick={() => handleGenerate("pdf")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
            >
              <Printer className="h-3.5 w-3.5" />
              {loading === "pdf" ? "Gerando PDF..." : "Baixar Kit PDF"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
