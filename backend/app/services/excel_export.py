import io

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.models.audit_log import AuditLog
from app.models.exam import Exam, StudentExamStatus
from app.schemas.conference import ExamConferenceResponse


def _resolve_option_label(options: list[dict], option_id: str | None) -> tuple[str, float]:
    if not option_id:
        return "Em branco", 0.0
    for opt in options:
        if opt.get("id") == option_id:
            return str(opt.get("label", option_id)), float(opt.get("points", 0.0))
    return option_id, 0.0


def build_conference_excel(
    exam: Exam,
    conference: ExamConferenceResponse,
    audit_logs: list[AuditLog],
) -> bytes:
    """Gera a planilha consolidada .xlsx (Consolidado + Detalhamento + Auditoria)."""
    wb = openpyxl.Workbook()

    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    subheader_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    bold_font = Font(bold=True, color="0F172A")

    # Aba 1: Consolidado (padrao FAMED MD11)
    ws = wb.active
    assert ws is not None
    ws.title = "Consolidado"

    ws.append([f"{exam.title} — {exam.discipline} ({exam.academic_term})"])
    ws["A1"].font = Font(bold=True, size=13, color="0F172A")
    ws.append(
        [
            f"Turno: {exam.shift.value} | Regra: {exam.grading_rule.value} | Média Geral: {conference.summary.average_final_grade:.2f}"
        ]
    )
    ws.append([])

    headers = ["Estudante", "Matrícula", "Situação"]
    for st in conference.stations:
        headers.append(f"Estação {st.station_number} ({st.max_score:.2f})")
    headers.extend(["Total", "Nota Final"])
    ws.append(headers)

    header_row_idx = ws.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center" if col_idx >= 3 else "left", vertical="center")

    for row_data in conference.rows:
        situacao = "Ausente" if row_data.student_status == StudentExamStatus.ABSENT else "Presente"
        line: list[object] = [
            row_data.name,
            row_data.registration_number or "",
            situacao,
        ]
        for cell in row_data.cells:
            if cell.cell_status == "EVALUATED" and cell.final_score is not None:
                line.append(round(cell.final_score, 4))
            elif cell.cell_status == "ABSENT":
                line.append("Ausente")
            else:
                line.append("Pendente")
        line.append(round(row_data.total_score, 4))
        line.append(round(row_data.final_grade, 4))
        ws.append(line)

        curr_row = ws.max_row
        for c_idx in range(4, len(headers) + 1):
            c = ws.cell(row=curr_row, column=c_idx)
            if isinstance(c.value, (int, float)):
                c.number_format = "0.00"
        ws.cell(row=curr_row, column=len(headers)).font = bold_font

    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = 28 if col_idx == 1 else 16

    # Aba 2: Detalhamento item por item
    ws_det = wb.create_sheet(title="Detalhamento por Item")
    det_headers = [
        "Estudante",
        "Matrícula",
        "Estação",
        "Bloco",
        "Quesito",
        "Anulado",
        "Marcação Original (Sala)",
        "Marcação Vigente",
        "Pontos Vigentes",
        "Nota Estação",
        "Observação ao Estudante",
        "Nota Interna",
    ]
    ws_det.append(det_headers)
    for col_idx in range(1, len(det_headers) + 1):
        c = ws_det.cell(row=1, column=col_idx)
        c.fill = subheader_fill
        c.font = bold_font

    stations_by_id = {s.id: s for s in exam.stations}
    for row_data in conference.rows:
        for cell in row_data.cells:
            if cell.cell_status != "EVALUATED":
                continue
            station = stations_by_id.get(cell.station_id)
            if station is None:
                continue
            for block in sorted(station.checklist_blocks, key=lambda b: b.order_index):
                for item in sorted(block.items, key=lambda i: i.order_index):
                    key = str(item.id)
                    raw_label, _ = _resolve_option_label(item.options, cell.raw_answers.get(key))
                    curr_label, curr_pts = _resolve_option_label(
                        item.options, cell.current_answers.get(key)
                    )
                    if item.is_annulled:
                        curr_pts = 0.0
                    ws_det.append(
                        [
                            row_data.name,
                            row_data.registration_number or "",
                            f"Estação {station.station_number} — {station.title}",
                            block.title,
                            item.prompt,
                            "Sim" if item.is_annulled else "Não",
                            raw_label,
                            curr_label,
                            round(curr_pts, 4),
                            round(cell.final_score or 0.0, 4),
                            cell.student_feedback or "",
                            cell.internal_note or "",
                        ]
                    )

    for col_idx, width in enumerate((26, 14, 28, 22, 36, 10, 20, 20, 14, 14, 30, 30), start=1):
        ws_det.column_dimensions[get_column_letter(col_idx)].width = width

    # Aba 3: Auditoria de revisoes
    ws_aud = wb.create_sheet(title="Auditoria")
    aud_headers = ["Data/Hora (UTC)", "Responsável", "Ação", "Alvo", "Justificativa", "Afetados"]
    ws_aud.append(aud_headers)
    for col_idx in range(1, len(aud_headers) + 1):
        c = ws_aud.cell(row=1, column=col_idx)
        c.fill = subheader_fill
        c.font = bold_font

    for log in audit_logs:
        ws_aud.append(
            [
                log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                f"{log.actor.name} ({log.actor.email})" if log.actor else str(log.actor_user_id),
                log.action,
                log.target_label,
                log.justification,
                log.affected_count,
            ]
        )

    for col_idx, width in enumerate((20, 30, 26, 32, 42, 12), start=1):
        ws_aud.column_dimensions[get_column_letter(col_idx)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()
