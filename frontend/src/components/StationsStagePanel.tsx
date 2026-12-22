import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import {
  CheckCircle2,
  ExternalLink,
  FileText,
  Paperclip,
  Plus,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { ApiError, stationsApi } from "../api/client";
import type { Station, StationUpdatePayload } from "../types/osce";
import { StationChecklistBuilder } from "./StationChecklistBuilder";

interface StationsStagePanelProps {
  examId: number;
  examStatus: string;
  showWeightField: boolean;
  onStationsCountChange?: (count: number) => void;
}

type StationSubTab = "meta" | "components" | "attachments" | "checklist";

export function StationsStagePanel({
  examId,
  examStatus,
  showWeightField,
  onStationsCountChange,
}: StationsStagePanelProps) {
  const [stations, setStations] = useState<Station[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [subTab, setSubTab] = useState<StationSubTab>("meta");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newTitle, setNewTitle] = useState("");
  const [creating, setCreating] = useState(false);

  const [editForm, setEditForm] = useState<StationUpdatePayload>({});
  const [savingStation, setSavingStation] = useState(false);
  const [stationSaved, setStationSaved] = useState(false);

  const [attLabel, setAttLabel] = useState("");
  const [attFile, setAttFile] = useState<File | null>(null);
  const [uploadingAtt, setUploadingAtt] = useState(false);

  const loadStations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await stationsApi.listByExam(examId);
      setStations(list);
      onStationsCountChange?.(list.length);
      if (list.length > 0) {
        setSelectedId((prev) =>
          prev && list.some((s) => s.id === prev) ? prev : list[0].id
        );
      } else {
        setSelectedId(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar estações.");
    } finally {
      setLoading(false);
    }
  }, [examId, onStationsCountChange]);

  useEffect(() => {
    loadStations();
  }, [loadStations]);

  const selectedStation = stations.find((s) => s.id === selectedId) || null;

  useEffect(() => {
    if (!selectedStation) return;
    setEditForm({
      station_number: selectedStation.station_number,
      title: selectedStation.title,
      major_area: selectedStation.major_area || "",
      system_name: selectedStation.system_name || "",
      competency: selectedStation.competency || "",
      scenario: selectedStation.scenario || "",
      clinical_case: selectedStation.clinical_case || "",
      use_door_command: selectedStation.use_door_command,
      door_command: selectedStation.door_command || "",
      use_desk_command: selectedStation.use_desk_command,
      desk_command: selectedStation.desk_command || "",
      use_examiner_notes: selectedStation.use_examiner_notes,
      examiner_notes: selectedStation.examiner_notes || "",
      use_actor_script: selectedStation.use_actor_script,
      actor_script: selectedStation.actor_script || "",
      use_materials: selectedStation.use_materials,
      materials_list: selectedStation.materials_list || "",
      weight: selectedStation.weight,
    });
    setStationSaved(false);
  }, [selectedStation?.id]);

  const handleCreateStation = async (e: FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const created = await stationsApi.create(examId, {
        title: newTitle.trim(),
      });
      setNewTitle("");
      const nextList = [...stations, created].sort(
        (a, b) => a.station_number - b.station_number
      );
      setStations(nextList);
      onStationsCountChange?.(nextList.length);
      setSelectedId(created.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao criar estação.");
    } finally {
      setCreating(false);
    }
  };

  const handleSaveStation = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!selectedStation) return;
    setSavingStation(true);
    setError(null);
    try {
      const updated = await stationsApi.update(selectedStation.id, editForm);
      setStations((prev) =>
        prev
          .map((s) => (s.id === updated.id ? updated : s))
          .sort((a, b) => a.station_number - b.station_number)
      );
      setStationSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao salvar estação.");
    } finally {
      setSavingStation(false);
    }
  };

  const handleDeleteStation = async (st: Station) => {
    if (!window.confirm(`Excluir a Estação ${st.station_number} (${st.title})?`)) return;
    setError(null);
    try {
      await stationsApi.remove(st.id);
      const nextList = stations.filter((s) => s.id !== st.id);
      setStations(nextList);
      onStationsCountChange?.(nextList.length);
      setSelectedId(nextList[0]?.id || null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao excluir estação.");
    }
  };

  const handleStationUpdated = (updated: Station) => {
    setStations((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
  };

  const handleUploadAttachment = async () => {
    if (!selectedStation || !attFile) return;
    setUploadingAtt(true);
    setError(null);
    try {
      const createdAtt = await stationsApi.uploadAttachment(
        selectedStation.id,
        attFile,
        attLabel
      );
      setStations((prev) =>
        prev.map((s) =>
          s.id === selectedStation.id
            ? { ...s, attachments: [...s.attachments, createdAtt] }
            : s
        )
      );
      setAttLabel("");
      setAttFile(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao enviar anexo.");
    } finally {
      setUploadingAtt(false);
    }
  };

  const handleDeleteAttachment = async (attId: number) => {
    if (!selectedStation) return;
    try {
      await stationsApi.deleteAttachment(selectedStation.id, attId);
      setStations((prev) =>
        prev.map((s) =>
          s.id === selectedStation.id
            ? {
                ...s,
                attachments: s.attachments.filter((a) => a.id !== attId),
              }
            : s
        )
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao excluir anexo.");
    }
  };

  return (
    <div className="space-y-4">
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Lista lateral de estacoes */}
        <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-4">
          <h2 className="text-sm font-bold uppercase tracking-wide text-slate-700">
            Estações ({stations.length})
          </h2>

          <form onSubmit={handleCreateStation} className="flex gap-2">
            <input
              type="text"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Título da nova estação..."
              className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm outline-none focus:border-teal-600"
            />
            <button
              type="submit"
              disabled={creating || !newTitle.trim()}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Criar
            </button>
          </form>

          {loading ? (
            <p className="py-4 text-center text-xs text-slate-500">Carregando...</p>
          ) : stations.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
              Adicione a primeira estação acima para começar a montar os comandos e o checklist.
            </p>
          ) : (
            <div className="space-y-2">
              {stations.map((st) => {
                const active = st.id === selectedId;
                const itemsCount = st.checklist_blocks.reduce(
                  (acc, b) => acc + b.items.length,
                  0
                );
                return (
                  <div
                    key={st.id}
                    onClick={() => setSelectedId(st.id)}
                    className={`cursor-pointer rounded-xl border p-3 transition ${
                      active
                        ? "border-teal-600 bg-teal-50/70"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-teal-800">
                          Estação {st.station_number}
                        </p>
                        <p className="truncate text-sm font-semibold text-slate-900">
                          {st.title}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {itemsCount} quesito(s) · Máx {st.max_score.toFixed(2)} pts
                        </p>
                      </div>
                      {examStatus === "DRAFT" && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteStation(st);
                          }}
                          className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                          title="Excluir estação"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Editor da estacao selecionada */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
          {!selectedStation ? (
            <div className="py-12 text-center text-sm text-slate-500">
              Selecione ou crie uma estação à esquerda para editar seus blocos e checklist.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                <div>
                  <span className="text-xs font-bold uppercase text-teal-700">
                    Estação {selectedStation.station_number}
                  </span>
                  <h3 className="text-lg font-bold text-slate-900">{selectedStation.title}</h3>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      { id: "meta", label: "Blueprint" },
                      { id: "components", label: "Comandos e Roteiro" },
                      {
                        id: "attachments",
                        label: `Anexos (${selectedStation.attachments.length})`,
                      },
                      { id: "checklist", label: "Checklist" },
                    ] as { id: StationSubTab; label: string }[]
                  ).map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setSubTab(t.id)}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                        subTab === t.id
                          ? "bg-teal-700 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
              </div>

              {subTab === "meta" && (
                <form onSubmit={handleSaveStation} className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Número da Estação
                      </label>
                      <input
                        type="number"
                        min={1}
                        max={50}
                        value={editForm.station_number || 1}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            station_number: Number(e.target.value) || 1,
                          })
                        }
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Título da Estação
                      </label>
                      <input
                        type="text"
                        required
                        value={editForm.title || ""}
                        onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Grande Área (Blueprint)
                      </label>
                      <input
                        type="text"
                        value={editForm.major_area || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, major_area: e.target.value })
                        }
                        placeholder="Ex: MFC, Clínica Médica, GO, Pediatria, Cirurgia"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Sistema / Tema
                      </label>
                      <input
                        type="text"
                        value={editForm.system_name || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, system_name: e.target.value })
                        }
                        placeholder="Ex: Musculo-Esquelético, Cardio, Sepse"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Competência Principal
                      </label>
                      <input
                        type="text"
                        value={editForm.competency || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, competency: e.target.value })
                        }
                        placeholder="Ex: Anamnese, Exame Físico, Prescrição"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Cenário
                      </label>
                      <input
                        type="text"
                        value={editForm.scenario || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, scenario: e.target.value })
                        }
                        placeholder="Ex: AMBULATÓRIO, UPA, ESF, HOSPITALAR"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    <div className={showWeightField ? "" : "sm:col-span-2"}>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        Caso Clínico
                      </label>
                      <input
                        type="text"
                        value={editForm.clinical_case || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, clinical_case: e.target.value })
                        }
                        placeholder="Ex: Osteoartrite de Joelho, IAM com supra de ST"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                      />
                    </div>
                    {showWeightField && (
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700">
                          Peso da Estação
                        </label>
                        <input
                          type="number"
                          step="0.5"
                          min={0.1}
                          value={editForm.weight ?? 1}
                          onChange={(e) =>
                            setEditForm({ ...editForm, weight: Number(e.target.value) || 1 })
                          }
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-600"
                        />
                      </div>
                    )}
                  </div>

                  <div className="flex items-center justify-end gap-3 pt-2">
                    {stationSaved && (
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700">
                        <CheckCircle2 className="h-4 w-4" />
                        Salvo
                      </span>
                    )}
                    <button
                      type="submit"
                      disabled={savingStation}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                    >
                      <Save className="h-4 w-4" />
                      {savingStation ? "Salvando..." : "Salvar Metadados"}
                    </button>
                  </div>
                </form>
              )}

              {subTab === "components" && (
                <form onSubmit={handleSaveStation} className="space-y-4">
                  {[
                    {
                      toggleKey: "use_door_command" as const,
                      textKey: "door_command" as const,
                      label: "Comando de Porta (antes do estudante entrar)",
                      placeholder: "Caso clínico resumido exibido na porta da sala...",
                    },
                    {
                      toggleKey: "use_desk_command" as const,
                      textKey: "desk_command" as const,
                      label: "Comando de Mesa (tarefas dentro da sala)",
                      placeholder: "Tarefas numeradas que o estudante deve executar na sala...",
                    },
                    {
                      toggleKey: "use_examiner_notes" as const,
                      textKey: "examiner_notes" as const,
                      label: "Orientações ao Examinador",
                      placeholder: "Instruções de condução, manobras esperadas e momentos de entrega de envelopes...",
                    },
                    {
                      toggleKey: "use_actor_script" as const,
                      textKey: "actor_script" as const,
                      label: "Roteiro do Paciente-Ator",
                      placeholder: "Postura, falas iniciais, o que só revelar se perguntado e limites do personagem...",
                    },
                    {
                      toggleKey: "use_materials" as const,
                      textKey: "materials_list" as const,
                      label: "Lista de Materiais Necessários na Sala",
                      placeholder: "Ex: Boneco monitorizado, DEA, envelopes, receituário, estetoscópio...",
                    },
                  ].map((block) => {
                    const enabled = Boolean(editForm[block.toggleKey]);
                    return (
                      <div
                        key={block.toggleKey}
                        className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5"
                      >
                        <label className="flex cursor-pointer items-center justify-between text-sm font-semibold text-slate-900">
                          <span>{block.label}</span>
                          <input
                            type="checkbox"
                            checked={enabled}
                            onChange={(e) =>
                              setEditForm({
                                ...editForm,
                                [block.toggleKey]: e.target.checked,
                              })
                            }
                            className="h-4 w-4 rounded border-slate-300 text-teal-700"
                          />
                        </label>
                        {enabled && (
                          <textarea
                            rows={3}
                            value={(editForm[block.textKey] as string) || ""}
                            onChange={(e) =>
                              setEditForm({
                                ...editForm,
                                [block.textKey]: e.target.value,
                              })
                            }
                            placeholder={block.placeholder}
                            className="mt-2.5 w-full rounded-lg border border-slate-300 bg-white p-2.5 text-sm outline-none focus:border-teal-600"
                          />
                        )}
                      </div>
                    );
                  })}

                  <div className="flex items-center justify-end gap-3">
                    {stationSaved && (
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700">
                        <CheckCircle2 className="h-4 w-4" />
                        Salvo
                      </span>
                    )}
                    <button
                      type="submit"
                      disabled={savingStation}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                    >
                      <Save className="h-4 w-4" />
                      {savingStation ? "Salvando..." : "Salvar Componentes"}
                    </button>
                  </div>
                </form>
              )}

              {subTab === "attachments" && (
                <div className="space-y-4">
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <h4 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                      <Paperclip className="h-4 w-4 text-teal-700" />
                      Anexar Exame, Imagem Clínica ou Receituário (PDF, PNG, JPG)
                    </h4>
                    <div className="mt-3 flex flex-wrap items-end gap-2">
                      <div className="min-w-[180px] flex-1">
                        <label className="mb-1 block text-xs font-medium text-slate-700">
                          Rótulo (opcional)
                        </label>
                        <input
                          type="text"
                          value={attLabel}
                          onChange={(e) => setAttLabel(e.target.value)}
                          placeholder="Ex: Envelope 1 - ECG"
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm outline-none focus:border-teal-600"
                        />
                      </div>
                      <div className="min-w-[220px] flex-1">
                        <label className="mb-1 block text-xs font-medium text-slate-700">
                          Arquivo
                        </label>
                        <input
                          type="file"
                          accept=".pdf,.png,.jpg,.jpeg,.webp"
                          onChange={(e: ChangeEvent<HTMLInputElement>) =>
                            setAttFile(e.target.files?.[0] || null)
                          }
                          className="block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                      </div>
                      <button
                        type="button"
                        disabled={!attFile || uploadingAtt}
                        onClick={handleUploadAttachment}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                      >
                        <Upload className="h-3.5 w-3.5" />
                        {uploadingAtt ? "Enviando..." : "Enviar Anexo"}
                      </button>
                    </div>
                  </div>

                  {selectedStation.attachments.length === 0 ? (
                    <p className="py-6 text-center text-sm text-slate-500">
                      Nenhum anexo enviado para esta estação.
                    </p>
                  ) : (
                    <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                      {selectedStation.attachments.map((att) => (
                        <div
                          key={att.id}
                          className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm"
                        >
                          <div className="flex items-center gap-2.5">
                            <FileText className="h-4 w-4 text-teal-700" />
                            <div>
                              <p className="font-medium text-slate-900">
                                {att.label || att.filename}
                              </p>
                              <p className="text-xs text-slate-500">
                                {att.filename} · {(att.file_size / 1024).toFixed(1)} KB
                              </p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() =>
                                stationsApi.openAttachment(
                                  selectedStation.id,
                                  att.id,
                                  att.filename
                                )
                              }
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              <ExternalLink className="h-3.5 w-3.5" />
                              Abrir
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteAttachment(att.id)}
                              className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                              title="Excluir anexo"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {subTab === "checklist" && (
                <StationChecklistBuilder
                  station={selectedStation}
                  onUpdated={handleStationUpdated}
                />
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
