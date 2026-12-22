import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, CheckCircle2, Plus, Save, Trash2 } from "lucide-react";
import { ApiError, stationsApi } from "../api/client";
import type {
  ChecklistBlockInput,
  ChecklistItemInput,
  ChecklistItemType,
  ChecklistOption,
  Station,
} from "../types/osce";

interface StationChecklistBuilderProps {
  station: Station;
  onUpdated: (station: Station) => void;
}

function makeOptId(): string {
  return `opt_${Math.random().toString(36).slice(2, 8)}`;
}

function createPresetOptions(preset: "binary" | "penalty" | "graded"): {
  item_type: ChecklistItemType;
  options: ChecklistOption[];
} {
  if (preset === "penalty") {
    return {
      item_type: "BINARY",
      options: [
        { id: makeOptId(), label: "Sim", points: 0 },
        { id: makeOptId(), label: "Não", points: -0.05 },
      ],
    };
  }
  if (preset === "graded") {
    return {
      item_type: "GRADED",
      options: [
        { id: makeOptId(), label: "Satisfatório", points: 0.3 },
        { id: makeOptId(), label: "Parcial", points: 0.15 },
        { id: makeOptId(), label: "Insatisfatório", points: 0 },
      ],
    };
  }
  return {
    item_type: "BINARY",
    options: [
      { id: makeOptId(), label: "Sim", points: 0.1 },
      { id: makeOptId(), label: "Não", points: 0 },
    ],
  };
}

function createDefaultItem(preset: "binary" | "penalty" | "graded" = "binary"): ChecklistItemInput {
  const { item_type, options } = createPresetOptions(preset);
  return {
    prompt: "",
    description: "",
    item_type,
    options,
    evaluated_by_actor: false,
    eliminatory_option_id: null,
  };
}

function computeBlockMax(blk: ChecklistBlockInput): number {
  const raw = blk.items.reduce((acc, item) => {
    const best = item.options.reduce((m, o) => Math.max(m, Number(o.points) || 0), 0);
    return acc + (best > 0 ? best : 0);
  }, 0);
  const capped = blk.max_score !== null && blk.max_score !== undefined ? Math.min(raw, blk.max_score) : raw;
  return Math.round(capped * 10000) / 10000;
}

export function StationChecklistBuilder({ station, onUpdated }: StationChecklistBuilderProps) {
  const [blocks, setBlocks] = useState<ChecklistBlockInput[]>([]);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (station.checklist_blocks.length > 0) {
      setBlocks(
        station.checklist_blocks.map((b) => ({
          title: b.title,
          max_score: b.max_score,
          items: b.items.map((it) => ({
            prompt: it.prompt,
            description: it.description || "",
            item_type: it.item_type,
            options: it.options.map((o) => ({ ...o })),
            evaluated_by_actor: it.evaluated_by_actor,
            eliminatory_option_id: it.eliminatory_option_id || null,
          })),
        }))
      );
    } else {
      setBlocks([
        {
          title: "Comunicação / Acolhimento",
          max_score: null,
          items: [createDefaultItem("penalty")],
        },
      ]);
    }
    setSavedNotice(false);
    setError(null);
  }, [station.id]);

  const stationMaxPreview =
    Math.round(blocks.reduce((sum, b) => sum + computeBlockMax(b), 0) * 10000) / 10000;

  const updateBlock = (bIdx: number, patch: Partial<ChecklistBlockInput>) => {
    setBlocks((prev) => prev.map((b, idx) => (idx === bIdx ? { ...b, ...patch } : b)));
    setSavedNotice(false);
  };

  const moveBlock = (bIdx: number, dir: -1 | 1) => {
    const target = bIdx + dir;
    if (target < 0 || target >= blocks.length) return;
    const copy = [...blocks];
    const [removed] = copy.splice(bIdx, 1);
    copy.splice(target, 0, removed);
    setBlocks(copy);
    setSavedNotice(false);
  };

  const updateItem = (bIdx: number, iIdx: number, patch: Partial<ChecklistItemInput>) => {
    setBlocks((prev) =>
      prev.map((b, idx) =>
        idx === bIdx
          ? {
              ...b,
              items: b.items.map((it, j) => (j === iIdx ? { ...it, ...patch } : it)),
            }
          : b
      )
    );
    setSavedNotice(false);
  };

  const addBlock = () => {
    setBlocks((prev) => [
      ...prev,
      {
        title: `Bloco ${prev.length + 1}`,
        max_score: null,
        items: [createDefaultItem("binary")],
      },
    ]);
    setSavedNotice(false);
  };

  const removeBlock = (bIdx: number) => {
    if (blocks.length <= 1) return;
    setBlocks((prev) => prev.filter((_, idx) => idx !== bIdx));
    setSavedNotice(false);
  };

  const addItem = (bIdx: number, preset: "binary" | "penalty" | "graded") => {
    const blk = blocks[bIdx];
    updateBlock(bIdx, { items: [...blk.items, createDefaultItem(preset)] });
  };

  const removeItem = (bIdx: number, iIdx: number) => {
    const blk = blocks[bIdx];
    if (blk.items.length <= 1) return;
    updateBlock(bIdx, { items: blk.items.filter((_, j) => j !== iIdx) });
  };

  const handleSaveChecklist = async () => {
    setError(null);
    for (let b = 0; b < blocks.length; b++) {
      if (!blocks[b].title.trim()) {
        setError(`O bloco ${b + 1} precisa de um título.`);
        return;
      }
      for (let i = 0; i < blocks[b].items.length; i++) {
        const it = blocks[b].items[i];
        if (!it.prompt.trim()) {
          setError(`Informe o texto do quesito ${i + 1} no bloco "${blocks[b].title}".`);
          return;
        }
        if (it.options.length < 2 || it.options.some((o) => !o.label.trim())) {
          setError(`Todas as opções do quesito "${it.prompt}" devem ter rótulo.`);
          return;
        }
      }
    }

    setSaving(true);
    try {
      const updated = await stationsApi.saveChecklist(station.id, blocks);
      onUpdated(updated);
      setSavedNotice(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao salvar checklist.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-teal-200 bg-teal-50/70 px-4 py-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
            Prévia da Nota Máxima da Estação
          </p>
          <p className="text-xl font-bold text-teal-900">{stationMaxPreview.toFixed(2)} pts</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {savedNotice && (
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-800">
              <CheckCircle2 className="h-4 w-4" />
              Checklist salvo
            </span>
          )}
          <button
            type="button"
            onClick={addBlock}
            className="inline-flex items-center gap-1.5 rounded-lg border border-teal-700 bg-white px-3 py-2 text-xs font-semibold text-teal-800 hover:bg-teal-50"
          >
            <Plus className="h-3.5 w-3.5" />
            Adicionar Bloco
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleSaveChecklist}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Salvando..." : "Salvar Checklist"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {blocks.map((block, bIdx) => (
        <div
          key={bIdx}
          className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-[240px] flex-1 flex-wrap items-center gap-2">
              <input
                type="text"
                value={block.title}
                onChange={(e) => updateBlock(bIdx, { title: e.target.value })}
                placeholder="Nome do bloco (ex: Anamnese, Exame Físico)"
                className="min-w-[220px] flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 outline-none focus:border-teal-600"
              />
              <div className="flex items-center gap-1.5">
                <label className="text-xs text-slate-600">Teto máx. (opcional):</label>
                <input
                  type="number"
                  step="0.05"
                  min={0}
                  value={block.max_score ?? ""}
                  onChange={(e) =>
                    updateBlock(bIdx, {
                      max_score: e.target.value === "" ? null : Number(e.target.value),
                    })
                  }
                  placeholder="Sem teto"
                  className="w-24 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs outline-none focus:border-teal-600"
                />
              </div>
              <span className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 ring-1 ring-slate-200">
                Máx: {computeBlockMax(block).toFixed(2)}
              </span>
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => moveBlock(bIdx, -1)}
                disabled={bIdx === 0}
                className="rounded p-1 text-slate-500 hover:bg-white disabled:opacity-30"
                title="Mover para cima"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => moveBlock(bIdx, 1)}
                disabled={bIdx === blocks.length - 1}
                className="rounded p-1 text-slate-500 hover:bg-white disabled:opacity-30"
                title="Mover para baixo"
              >
                <ArrowDown className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => removeBlock(bIdx)}
                disabled={blocks.length <= 1}
                className="rounded p-1 text-red-500 hover:bg-red-50 disabled:opacity-30"
                title="Remover bloco"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {block.items.map((item, iIdx) => (
              <div
                key={iIdx}
                className="space-y-3 rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex-1 space-y-2">
                    <input
                      type="text"
                      value={item.prompt}
                      onChange={(e) => updateItem(bIdx, iIdx, { prompt: e.target.value })}
                      placeholder={`Quesito ${iIdx + 1} (ex: Perguntou sobre localização da dor?)`}
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-900 outline-none focus:border-teal-600"
                    />
                    <input
                      type="text"
                      value={item.description || ""}
                      onChange={(e) => updateItem(bIdx, iIdx, { description: e.target.value })}
                      placeholder="Critério detalhado / orientações ao examinador (opcional)"
                      className="w-full rounded-lg border border-slate-200 px-3 py-1 text-xs text-slate-600 outline-none focus:border-teal-600"
                    />
                  </div>

                  <button
                    type="button"
                    onClick={() => removeItem(bIdx, iIdx)}
                    disabled={block.items.length <= 1}
                    className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-30"
                    title="Remover quesito"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                {/* Opcoes e pontuacoes */}
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-600">
                      Opções de resposta e pontuação (aceita valores negativos para penalidades):
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        updateItem(bIdx, iIdx, {
                          item_type: "GRADED",
                          options: [
                            ...item.options,
                            { id: makeOptId(), label: "Nova opção", points: 0 },
                          ],
                        })
                      }
                      className="text-xs font-semibold text-teal-700 hover:underline"
                    >
                      + Opção
                    </button>
                  </div>

                  <div className="grid gap-2 sm:grid-cols-3">
                    {item.options.map((opt, oIdx) => (
                      <div
                        key={opt.id}
                        className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 p-1.5"
                      >
                        <input
                          type="text"
                          value={opt.label}
                          onChange={(e) => {
                            const nextOpts = item.options.map((o, k) =>
                              k === oIdx ? { ...o, label: e.target.value } : o
                            );
                            updateItem(bIdx, iIdx, { options: nextOpts });
                          }}
                          className="min-w-0 flex-1 rounded border border-slate-200 bg-white px-2 py-1 text-xs font-medium outline-none focus:border-teal-600"
                        />
                        <input
                          type="number"
                          step="0.025"
                          value={opt.points}
                          onChange={(e) => {
                            const nextOpts = item.options.map((o, k) =>
                              k === oIdx ? { ...o, points: Number(e.target.value) || 0 } : o
                            );
                            updateItem(bIdx, iIdx, { options: nextOpts });
                          }}
                          className="w-16 rounded border border-slate-200 bg-white px-1.5 py-1 text-right text-xs font-semibold outline-none focus:border-teal-600"
                        />
                        {item.options.length > 2 && (
                          <button
                            type="button"
                            onClick={() => {
                              const nextOpts = item.options.filter((_, k) => k !== oIdx);
                              const nextElim =
                                item.eliminatory_option_id === opt.id
                                  ? null
                                  : item.eliminatory_option_id;
                              updateItem(bIdx, iIdx, {
                                options: nextOpts,
                                eliminatory_option_id: nextElim,
                              });
                            }}
                            className="px-1 text-xs text-slate-400 hover:text-red-600"
                            title="Remover opção"
                          >
                            ×
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Flags adicionais do quesito */}
                <div className="flex flex-wrap items-center gap-4 border-t border-slate-100 pt-2 text-xs text-slate-600">
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={item.evaluated_by_actor}
                      onChange={(e) =>
                        updateItem(bIdx, iIdx, { evaluated_by_actor: e.target.checked })
                      }
                      className="h-3.5 w-3.5 rounded border-slate-300 text-teal-700"
                    />
                    Avaliado pelo paciente-ator (ex: Empatia)
                  </label>

                  <div className="flex items-center gap-1.5">
                    <span>Regra eliminatória (zera estação):</span>
                    <select
                      value={item.eliminatory_option_id || ""}
                      onChange={(e) =>
                        updateItem(bIdx, iIdx, {
                          eliminatory_option_id: e.target.value || null,
                        })
                      }
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs outline-none focus:border-teal-600"
                    >
                      <option value="">Nenhuma</option>
                      {item.options.map((o) => (
                        <option key={o.id} value={o.id}>
                          Se marcar "{o.label}" → zera
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              onClick={() => addItem(bIdx, "binary")}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              + Binário (Sim/Não)
            </button>
            <button
              type="button"
              onClick={() => addItem(bIdx, "graded")}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              + Graduado (3 níveis)
            </button>
            <button
              type="button"
              onClick={() => addItem(bIdx, "penalty")}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              + Penalidade (-0,05)
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
