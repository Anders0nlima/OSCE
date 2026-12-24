import io
import unicodedata

from fastapi import HTTPException, status
import openpyxl
from openpyxl.styles import Font, PatternFill

from app.models.station import ChecklistBlock, ChecklistItem, ChecklistItemType, Station


def _norm(val: object) -> str:
    text = str(val or "").strip().lower()
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


def build_station_template_xlsx() -> bytes:
    """Gera planilha Excel padronizada para importacao de uma estacao e seu checklist."""
    wb = openpyxl.Workbook()

    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    ws_meta = wb.active
    assert ws_meta is not None
    ws_meta.title = "Estacao"
    ws_meta.append(["Campo", "Valor"])
    for col in (1, 2):
        ws_meta.cell(row=1, column=col).fill = header_fill
        ws_meta.cell(row=1, column=col).font = header_font

    meta_rows = [
        ["Titulo", "Estação Exemplo — Dor Torácica"],
        ["Grande Area", "Urgência e Emergência"],
        ["Sistema", "Cardio"],
        ["Competencia", "Diagnóstico e Conduta"],
        ["Cenario", "UPA"],
        ["Caso Clinico", "IAM com supra de ST"],
        ["Comando de Porta", "Mulher, 62 anos, dor torácica em aperto há 2 horas."],
        ["Comando de Mesa", "1. Solicite exames iniciais. 2. Informe o diagnóstico."],
        ["Orientacoes Examinador", "Entregar ECG após o aluno solicitar."],
        ["Roteiro Ator", "Referir dor em aperto irradiada para MSE."],
        ["Materiais", "Boneco monitorizado, Envelope 1 com ECG."],
        ["Peso", "1.0"],
    ]
    for r in meta_rows:
        ws_meta.append(r)
    ws_meta.column_dimensions["A"].width = 26
    ws_meta.column_dimensions["B"].width = 65

    ws_chk = wb.create_sheet(title="Checklist")
    chk_headers = [
        "Bloco",
        "Teto Bloco",
        "Quesito",
        "Descricao",
        "Opcao 1",
        "Pontos 1",
        "Opcao 2",
        "Pontos 2",
        "Opcao 3",
        "Pontos 3",
        "Avaliado pelo Ator",
        "Opcao Eliminatoria",
    ]
    ws_chk.append(chk_headers)
    for col_idx in range(1, len(chk_headers) + 1):
        ws_chk.cell(row=1, column=col_idx).fill = header_fill
        ws_chk.cell(row=1, column=col_idx).font = header_font

    ws_chk.append(
        [
            "Comunicação",
            "",
            "Apresentou-se à paciente?",
            "",
            "Sim",
            0,
            "Não",
            -0.05,
            "",
            "",
            "Sim",
            "",
        ]
    )
    ws_chk.append(
        [
            "Diagnóstico",
            0.6,
            "Estabeleceu o diagnóstico correto?",
            "IAMCSST pontua total; SCA pontua metade",
            "IAMCSST",
            0.6,
            "SCA",
            0.3,
            "Não",
            0,
            "Não",
            "",
        ]
    )
    for idx, width in enumerate((20, 12, 34, 30, 14, 10, 14, 10, 14, 10, 18, 20), start=1):
        ws_chk.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def parse_station_excel(file_bytes: bytes, exam_id: int, station_number: int) -> Station:
    """Converte uma planilha Excel padronizada em um objeto Station + Checklist completo."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não foi possível ler o arquivo Excel (.xlsx).",
        ) from exc

    sheet_names_norm = {_norm(name): name for name in wb.sheetnames}
    if "estacao" not in sheet_names_norm or "checklist" not in sheet_names_norm:
        wb.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A planilha deve conter as abas 'Estacao' e 'Checklist'. Baixe o modelo padrão.",
        )

    ws_meta = wb[sheet_names_norm["estacao"]]
    meta_map: dict[str, str] = {}
    for row in ws_meta.iter_rows(min_row=2, values_only=True):
        if not row or not row[0]:
            continue
        k = _norm(row[0])
        v = str(row[1]).strip() if len(row) > 1 and row[1] is not None else ""
        meta_map[k] = v

    title = meta_map.get("titulo", "").strip()
    if not title:
        wb.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O campo 'Titulo' na aba 'Estacao' é obrigatório.",
        )

    try:
        weight = float(meta_map.get("peso") or 1.0)
        if weight <= 0:
            weight = 1.0
    except ValueError:
        weight = 1.0

    door_cmd = meta_map.get("comando de porta", "")
    desk_cmd = meta_map.get("comando de mesa", "")
    exam_notes = meta_map.get("orientacoes examinador", "")
    actor_scr = meta_map.get("roteiro ator", "")
    mat_list = meta_map.get("materiais", "")

    station = Station(
        exam_id=exam_id,
        station_number=station_number,
        title=title,
        major_area=meta_map.get("grande area") or None,
        system_name=meta_map.get("sistema") or None,
        competency=meta_map.get("competencia") or None,
        scenario=meta_map.get("cenario") or None,
        clinical_case=meta_map.get("caso clinico") or None,
        use_door_command=bool(door_cmd),
        door_command=door_cmd or None,
        use_desk_command=bool(desk_cmd),
        desk_command=desk_cmd or None,
        use_examiner_notes=bool(exam_notes),
        examiner_notes=exam_notes or None,
        use_actor_script=bool(actor_scr),
        actor_script=actor_scr or None,
        use_materials=bool(mat_list),
        materials_list=mat_list or None,
        weight=weight,
    )

    ws_chk = wb[sheet_names_norm["checklist"]]
    chk_rows = list(ws_chk.iter_rows(values_only=True))
    wb.close()

    if len(chk_rows) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A aba 'Checklist' precisa conter pelo menos 1 quesito.",
        )

    headers = [_norm(c) for c in chk_rows[0]]
    col_idx = {h: i for i, h in enumerate(headers)}
    if "bloco" not in col_idx or "quesito" not in col_idx:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A aba 'Checklist' deve conter as colunas 'Bloco' e 'Quesito'.",
        )

    blocks_by_title: dict[str, ChecklistBlock] = {}
    blocks_ordered: list[ChecklistBlock] = []

    for row_num, row in enumerate(chk_rows[1:], start=2):
        if not any(str(c or "").strip() for c in row):
            continue

        def cell_str(col_name: str) -> str:
            idx = col_idx.get(col_name)
            if idx is None or idx >= len(row) or row[idx] is None:
                return ""
            return str(row[idx]).strip()

        def cell_float(col_name: str) -> float | None:
            raw = cell_str(col_name)
            if not raw:
                return None
            try:
                return float(raw.replace(",", "."))
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Valor numérico inválido na coluna '{col_name}', linha {row_num}: '{raw}'.",
                ) from exc

        block_title = cell_str("bloco") or "Geral"
        prompt = cell_str("quesito")
        if not prompt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Quesito vazio na linha {row_num} da aba 'Checklist'.",
            )

        if block_title not in blocks_by_title:
            blk = ChecklistBlock(
                order_index=len(blocks_ordered),
                title=block_title,
                max_score=cell_float("teto bloco"),
            )
            blocks_by_title[block_title] = blk
            blocks_ordered.append(blk)
        else:
            blk = blocks_by_title[block_title]
            if blk.max_score is None:
                blk.max_score = cell_float("teto bloco")

        options: list[dict] = []
        for idx_opt in (1, 2, 3):
            lbl = cell_str(f"opcao {idx_opt}")
            pts = cell_float(f"pontos {idx_opt}")
            if lbl:
                options.append(
                    {
                        "id": f"opt_{idx_opt}",
                        "label": lbl,
                        "points": pts if pts is not None else 0.0,
                    }
                )

        if len(options) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"O quesito '{prompt}' (linha {row_num}) precisa de pelo menos 2 opções.",
            )

        actor_flag = _norm(cell_str("avaliado pelo ator")) in {"sim", "true", "1", "s"}
        elim_label = _norm(cell_str("opcao eliminatoria"))
        elim_id = None
        if elim_label:
            matched = next((o["id"] for o in options if _norm(o["label"]) == elim_label), None)
            if matched is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Opção eliminatória '{cell_str('opcao eliminatoria')}' não corresponde às opções da linha {row_num}.",
                )
            elim_id = matched

        item = ChecklistItem(
            order_index=len(blk.items),
            prompt=prompt,
            description=cell_str("descricao") or None,
            item_type=ChecklistItemType.GRADED if len(options) >= 3 else ChecklistItemType.BINARY,
            options=options,
            evaluated_by_actor=actor_flag,
            eliminatory_option_id=elim_id,
        )
        blk.items.append(item)

    if not blocks_ordered:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum quesito válido encontrado na aba 'Checklist'.",
        )

    station.checklist_blocks = blocks_ordered
    return station
