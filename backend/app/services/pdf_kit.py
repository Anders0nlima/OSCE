import base64
import html
import io
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from app.models.exam import Exam
from app.models.station import Station

PRINT_SECTIONS_ALL = (
    "doors",
    "desks",
    "examiners",
    "actors",
    "materials",
    "attachments",
    "checklists",
)


def _esc(val: str | None) -> str:
    return html.escape(val or "").replace("\n", "<br/>")


def _encode_image_data_uri(path_str: str, content_type: str) -> str | None:
    path = Path(path_str)
    if not path.exists():
        return None
    data = path.read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{content_type};base64,{b64}"


def render_print_kit_html(
    exam: Exam,
    stations: list[Station],
    sections: set[str] | None = None,
    large_font: bool = False,
) -> str:
    """Gera o HTML formatado para impressao do Kit do OSCE (com modo de fonte ampliada)."""
    active = sections if sections else set(PRINT_SECTIONS_ALL)
    stations_sorted = sorted(stations, key=lambda s: s.station_number)

    base_font = "15pt" if large_font else "10.5pt"
    heading_font = "22pt" if large_font else "16pt"
    door_font = "18pt" if large_font else "13pt"
    line_height = "1.6" if large_font else "1.45"

    blocks_html: list[str] = []

    def add_page(badge: str, station_title: str, body_html: str) -> None:
        blocks_html.append(
            f"""
            <section class="page-block">
              <div class="header-bar">
                <div class="meta">{html.escape(exam.title)} · {html.escape(exam.discipline)} ({html.escape(exam.academic_term)})</div>
                <span class="badge">{html.escape(badge)}</span>
              </div>
              <h1>{html.escape(station_title)}</h1>
              <div class="content">{body_html}</div>
            </section>
            """
        )

    # 1. Comandos de Porta
    if "doors" in active:
        for st in stations_sorted:
            if st.use_door_command and st.door_command:
                add_page(
                    f"COMANDO DE PORTA — ESTAÇÃO {st.station_number}",
                    f"Estação {st.station_number}: {st.title}",
                    f'<div class="door-box">{_esc(st.door_command)}</div>',
                )

    # 2. Comandos de Mesa
    if "desks" in active:
        for st in stations_sorted:
            if st.use_desk_command and st.desk_command:
                add_page(
                    f"COMANDO DE MESA — ESTAÇÃO {st.station_number}",
                    f"Estação {st.station_number}: {st.title}",
                    f'<div class="door-box">{_esc(st.desk_command)}</div>',
                )

    # 3. Roteiros dos Pacientes-Atores
    if "actors" in active:
        for st in stations_sorted:
            if st.use_actor_script and st.actor_script:
                add_page(
                    f"ROTEIRO DO PACIENTE-ATOR — ESTAÇÃO {st.station_number}",
                    f"Estação {st.station_number}: {st.title}",
                    f'<div class="script-box">{_esc(st.actor_script)}</div>',
                )

    # 4. Orientacoes aos Examinadores
    if "examiners" in active:
        for st in stations_sorted:
            if st.use_examiner_notes and st.examiner_notes:
                add_page(
                    f"ORIENTAÇÕES AO EXAMINADOR — ESTAÇÃO {st.station_number}",
                    f"Estação {st.station_number}: {st.title}",
                    f'<div class="script-box">{_esc(st.examiner_notes)}</div>',
                )

    # 5. Mapa Consolidado de Materiais por Sala
    if "materials" in active:
        rows_html = []
        for st in stations_sorted:
            mat_text = (
                _esc(st.materials_list)
                if st.use_materials and st.materials_list
                else "<em>Sem materiais específicos cadastrados</em>"
            )
            rows_html.append(
                f"""
                <tr>
                  <td style="width: 12%; font-weight: bold;">Estação {st.station_number}</td>
                  <td style="width: 28%;">{html.escape(st.title)}<br/><small>{html.escape(st.scenario or "")}</small></td>
                  <td>{mat_text}</td>
                </tr>
                """
            )
        if rows_html:
            add_page(
                "MAPA DE MATERIAIS POR SALA",
                f"Lista Consolidada de Materiais — {exam.title}",
                f"""
                <table>
                  <thead>
                    <tr>
                      <th>Estação</th>
                      <th>Título / Cenário</th>
                      <th>Materiais Necessários</th>
                    </tr>
                  </thead>
                  <tbody>
                    {''.join(rows_html)}
                  </tbody>
                </table>
                """,
            )

    # 6. Anexos de Imagem (exames complementares)
    if "attachments" in active:
        for st in stations_sorted:
            img_atts = [
                a for a in st.attachments if (a.content_type or "").startswith("image/")
            ]
            for att in img_atts:
                data_uri = _encode_image_data_uri(att.storage_path, att.content_type)
                if data_uri:
                    add_page(
                        f"MATERIAL DE APOIO — ESTAÇÃO {st.station_number}",
                        att.label or att.filename,
                        f'<div class="img-wrap"><img src="{data_uri}" alt="{html.escape(att.filename)}" /></div>',
                    )

    # 7. Checklists em Papel (Plano B)
    if "checklists" in active:
        for st in stations_sorted:
            if not st.checklist_blocks:
                continue
            chk_rows: list[str] = []
            for blk in sorted(st.checklist_blocks, key=lambda b: b.order_index):
                cap_txt = (
                    f" (Teto máx: {blk.max_score:.2f})" if blk.max_score is not None else ""
                )
                chk_rows.append(
                    f'<tr class="blk-row"><td colspan="3">{html.escape(blk.title)}{cap_txt}</td></tr>'
                )
                for item in sorted(blk.items, key=lambda i: i.order_index):
                    opts_txt = " &nbsp;|&nbsp; ".join(
                        f"[ &nbsp; ] {html.escape(str(o.get('label', '')))} ({o.get('points', 0)})"
                        for o in item.options
                    )
                    desc_html = (
                        f"<br/><small>{_esc(item.description)}</small>" if item.description else ""
                    )
                    chk_rows.append(
                        f"""
                        <tr>
                          <td style="width: 48%;">{_esc(item.prompt)}{desc_html}</td>
                          <td style="width: 38%;">{opts_txt}</td>
                          <td style="width: 14%;"></td>
                        </tr>
                        """
                    )

            add_page(
                f"CHECKLIST EM PAPEL (PLANO B) — ESTAÇÃO {st.station_number}",
                f"Estação {st.station_number}: {st.title}",
                f"""
                <div class="paper-meta">
                  <span><strong>Estudante:</strong> ________________________________________________</span>
                  <span><strong>Avaliador:</strong> __________________________ <strong>Nota:</strong> ________</span>
                </div>
                <table>
                  <thead>
                    <tr>
                      <th>Quesito</th>
                      <th>Opções / Pontuação</th>
                      <th>Obs.</th>
                    </tr>
                  </thead>
                  <tbody>
                    {''.join(chk_rows)}
                  </tbody>
                </table>
                """,
            )

    if not blocks_html:
        add_page(
            "KIT DE IMPRESSÃO",
            exam.title,
            "<p>Nenhum componente habilitado foi encontrado para as seções selecionadas.</p>",
        )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>Kit de Impressão — {html.escape(exam.title)}</title>
  <style>
    @page {{
      size: A4;
      margin: 16mm;
    }}
    body {{
      font-family: "Liberation Sans", Arial, sans-serif;
      font-size: {base_font};
      line-height: {line_height};
      color: #0f172a;
      margin: 0;
    }}
    .page-block {{
      page-break-after: always;
    }}
    .page-block:last-child {{
      page-break-after: auto;
    }}
    .header-bar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 2px solid #0f766e;
      padding-bottom: 6px;
      margin-bottom: 14px;
    }}
    .meta {{
      font-size: 9pt;
      color: #475569;
    }}
    .badge {{
      background: #0f766e;
      color: #ffffff;
      font-size: 8.5pt;
      font-weight: bold;
      padding: 3px 8px;
      border-radius: 4px;
    }}
    h1 {{
      font-size: {heading_font};
      margin: 0 0 14px 0;
      color: #0f172a;
    }}
    .door-box {{
      font-size: {door_font};
      border: 2px solid #cbd5e1;
      border-radius: 8px;
      padding: 18px;
      background: #f8fafc;
    }}
    .script-box {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 14px;
      background: #ffffff;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 8px;
    }}
    th, td {{
      border: 1px solid #cbd5e1;
      padding: 7px 8px;
      vertical-align: top;
      text-align: left;
    }}
    th {{
      background: #f1f5f9;
      font-weight: bold;
    }}
    .blk-row td {{
      background: #e2e8f0;
      font-weight: bold;
    }}
    .paper-meta {{
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin-bottom: 10px;
      font-size: 9.5pt;
    }}
    .img-wrap {{
      text-align: center;
      margin-top: 12px;
    }}
    .img-wrap img {{
      max-width: 100%;
      max-height: 220mm;
      border: 1px solid #cbd5e1;
    }}
  </style>
</head>
<body>
  {''.join(blocks_html)}
</body>
</html>
"""


def build_print_kit_pdf(
    exam: Exam,
    stations: list[Station],
    sections: set[str] | None = None,
    large_font: bool = False,
) -> bytes:
    """Renderiza o HTML do Kit via WeasyPrint e anexa eventuais PDFs complementares."""
    from weasyprint import HTML

    html_str = render_print_kit_html(
        exam=exam,
        stations=stations,
        sections=sections,
        large_font=large_font,
    )
    main_pdf_bytes = HTML(string=html_str).write_pdf()

    active = sections if sections else set(PRINT_SECTIONS_ALL)
    if "attachments" not in active:
        return main_pdf_bytes

    pdf_attachments = []
    for st in sorted(stations, key=lambda s: s.station_number):
        for att in st.attachments:
            if (att.content_type == "application/pdf") or att.filename.lower().endswith(".pdf"):
                p = Path(att.storage_path)
                if p.exists():
                    pdf_attachments.append(p)

    if not pdf_attachments:
        return main_pdf_bytes

    writer = PdfWriter()
    main_reader = PdfReader(io.BytesIO(main_pdf_bytes))
    for page in main_reader.pages:
        writer.add_page(page)

    for pdf_path in pdf_attachments:
        try:
            att_reader = PdfReader(str(pdf_path))
            for page in att_reader.pages:
                writer.add_page(page)
        except Exception:
            continue

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
