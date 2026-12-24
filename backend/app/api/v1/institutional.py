import io

from fastapi import APIRouter, Depends, Query, Response
import openpyxl
from openpyxl.styles import Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import require_roles
from app.models.evaluation import Evaluation
from app.models.exam import Exam, ExamStatus
from app.models.station import ChecklistBlock, Station
from app.models.user import User, UserRole
from app.schemas.institutional import (
    AreaPerformanceMetric,
    DifficultItemMetric,
    InstitutionalExamItem,
    InstitutionalOverviewResponse,
)
from app.services.scoring import calculate_final_exam_score, calculate_station_max_score

router = APIRouter(prefix="/institutional", tags=["Direcao e NDE"])


async def _compute_overview(
    db: AsyncSession,
    academic_term: str | None = None,
    discipline: str | None = None,
    status_filter: ExamStatus | None = None,
) -> InstitutionalOverviewResponse:
    stmt = (
        select(Exam)
        .options(
            selectinload(Exam.enrolled_students),
            selectinload(Exam.stations)
            .selectinload(Station.checklist_blocks)
            .selectinload(ChecklistBlock.items),
        )
        .order_by(Exam.created_at.desc())
    )
    if academic_term:
        stmt = stmt.where(Exam.academic_term == academic_term.strip())
    if discipline:
        stmt = stmt.where(Exam.discipline == discipline.strip())
    if status_filter:
        stmt = stmt.where(Exam.status == status_filter)

    exams = (await db.execute(stmt)).scalars().all()
    if not exams:
        return InstitutionalOverviewResponse(
            total_exams=0,
            published_exams=0,
            total_evaluations=0,
            average_final_grade=0.0,
            exams=[],
            by_major_area=[],
            by_competency=[],
            difficult_items=[],
        )

    exam_ids = [e.id for e in exams]
    evals = (
        await db.execute(select(Evaluation).where(Evaluation.exam_id.in_(exam_ids)))
    ).scalars().all()

    evals_by_exam: dict[int, list[Evaluation]] = {}
    evals_by_station: dict[int, list[Evaluation]] = {}
    for ev in evals:
        evals_by_exam.setdefault(ev.exam_id, []).append(ev)
        evals_by_station.setdefault(ev.station_id, []).append(ev)

    exam_items: list[InstitutionalExamItem] = []
    all_final_grades: list[float] = []
    area_acc: dict[str, dict] = {}
    comp_acc: dict[str, dict] = {}
    difficult_candidates: list[DifficultItemMetric] = []

    for exam in exams:
        stations_sorted = sorted(exam.stations, key=lambda s: s.station_number)
        st_max_list = [calculate_station_max_score(s.checklist_blocks) for s in stations_sorted]
        st_weights = [s.weight for s in stations_sorted]
        ex_evals = evals_by_exam.get(exam.id, [])

        by_stu_st = {(ev.student_id, ev.station_id): ev.final_score for ev in ex_evals}
        stu_ids_evaluated = {ev.student_id for ev in ex_evals}

        exam_grades: list[float] = []
        for stu_id in stu_ids_evaluated:
            scores = [by_stu_st.get((stu_id, st.id), 0.0) for st in stations_sorted]
            grade = calculate_final_exam_score(
                station_scores=scores,
                station_weights=st_weights,
                station_max_scores=st_max_list,
                grading_rule=exam.grading_rule,
                target_scale=exam.target_scale,
            )
            exam_grades.append(grade)
            all_final_grades.append(grade)

        avg_exam_grade = round(sum(exam_grades) / len(exam_grades), 2) if exam_grades else 0.0
        exam_items.append(
            InstitutionalExamItem(
                exam_id=exam.id,
                title=exam.title,
                academic_term=exam.academic_term,
                discipline=exam.discipline,
                shift=exam.shift.value,
                status=exam.status.value,
                stations_count=len(stations_sorted),
                students_count=len(exam.enrolled_students),
                evaluated_students_count=len(stu_ids_evaluated),
                average_final_grade=avg_exam_grade,
            )
        )

        # Estatisticas por Grande Area, Competencia e Itens
        for st, st_max in zip(stations_sorted, st_max_list):
            st_evals = evals_by_station.get(st.id, [])
            if st_max > 0 and st_evals:
                pcts = [max(0.0, min(100.0, (ev.final_score / st_max) * 100.0)) for ev in st_evals]
                if st.major_area:
                    bucket = area_acc.setdefault(
                        st.major_area, {"stations": 0, "evals": 0, "pct_sum": 0.0}
                    )
                    bucket["stations"] += 1
                    bucket["evals"] += len(pcts)
                    bucket["pct_sum"] += sum(pcts)
                if st.competency:
                    bucket = comp_acc.setdefault(
                        st.competency, {"stations": 0, "evals": 0, "pct_sum": 0.0}
                    )
                    bucket["stations"] += 1
                    bucket["evals"] += len(pcts)
                    bucket["pct_sum"] += sum(pcts)

            if st_evals:
                for blk in st.checklist_blocks:
                    for item in blk.items:
                        if item.is_annulled:
                            continue
                        opts = item.options or []
                        best_pts = max((float(o.get("points", 0.0)) for o in opts), default=0.0)
                        if best_pts <= 0:
                            continue
                        pts_map = {o["id"]: float(o.get("points", 0.0)) for o in opts}
                        item_pcts: list[float] = []
                        for ev in st_evals:
                            sel_id = (ev.current_answers or {}).get(str(item.id))
                            got = pts_map.get(sel_id, 0.0) if sel_id else 0.0
                            item_pcts.append(max(0.0, min(100.0, (got / best_pts) * 100.0)))
                        difficult_candidates.append(
                            DifficultItemMetric(
                                station_id=st.id,
                                station_title=st.title,
                                discipline=exam.discipline,
                                academic_term=exam.academic_term,
                                prompt=item.prompt,
                                evaluations_count=len(item_pcts),
                                average_percentage=round(sum(item_pcts) / len(item_pcts), 1),
                            )
                        )

    by_major_area = sorted(
        [
            AreaPerformanceMetric(
                label=k,
                stations_count=v["stations"],
                evaluations_count=v["evals"],
                average_percentage=round(v["pct_sum"] / v["evals"], 1) if v["evals"] else 0.0,
            )
            for k, v in area_acc.items()
        ],
        key=lambda x: x.average_percentage,
    )

    by_competency = sorted(
        [
            AreaPerformanceMetric(
                label=k,
                stations_count=v["stations"],
                evaluations_count=v["evals"],
                average_percentage=round(v["pct_sum"] / v["evals"], 1) if v["evals"] else 0.0,
            )
            for k, v in comp_acc.items()
        ],
        key=lambda x: x.average_percentage,
    )

    difficult_items = sorted(difficult_candidates, key=lambda x: x.average_percentage)[:15]

    return InstitutionalOverviewResponse(
        total_exams=len(exams),
        published_exams=sum(1 for e in exams if e.status == ExamStatus.PUBLISHED),
        total_evaluations=len(evals),
        average_final_grade=(
            round(sum(all_final_grades) / len(all_final_grades), 2)
            if all_final_grades
            else 0.0
        ),
        exams=exam_items,
        by_major_area=by_major_area,
        by_competency=by_competency,
        difficult_items=difficult_items,
    )


@router.get("/overview", response_model=InstitutionalOverviewResponse)
async def get_institutional_overview(
    academic_term: str | None = Query(default=None),
    discipline: str | None = Query(default=None),
    status_filter: ExamStatus | None = Query(default=None, alias="status"),
    _current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InstitutionalOverviewResponse:
    """Painel institucional para Direcao e NDE com indicadores pedagogicos agregados."""
    return await _compute_overview(db, academic_term, discipline, status_filter)


@router.get("/report-excel")
async def export_institutional_report_excel(
    academic_term: str | None = Query(default=None),
    discipline: str | None = Query(default=None),
    _current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Exporta relatorio pedagogico institucional (.xlsx) para Direcao e NDE."""
    overview = await _compute_overview(db, academic_term, discipline, None)

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "Resumo por Prova"
    h1 = ["Prova", "Período", "Disciplina", "Turno", "Status", "Estações", "Inscritos", "Avaliados", "Média"]
    ws1.append(h1)
    for col in range(1, len(h1) + 1):
        ws1.cell(row=1, column=col).fill = header_fill
        ws1.cell(row=1, column=col).font = header_font
    for ex in overview.exams:
        ws1.append(
            [
                ex.title,
                ex.academic_term,
                ex.discipline,
                ex.shift,
                ex.status,
                ex.stations_count,
                ex.students_count,
                ex.evaluated_students_count,
                ex.average_final_grade,
            ]
        )

    ws2 = wb.create_sheet(title="Areas e Competencias")
    h2 = ["Dimensão", "Categoria", "Estações", "Avaliações", "Aproveitamento (%)"]
    ws2.append(h2)
    for col in range(1, len(h2) + 1):
        ws2.cell(row=1, column=col).fill = header_fill
        ws2.cell(row=1, column=col).font = header_font
    for a in overview.by_major_area:
        ws2.append(["Grande Área", a.label, a.stations_count, a.evaluations_count, a.average_percentage])
    for c in overview.by_competency:
        ws2.append(["Competência", c.label, c.stations_count, c.evaluations_count, c.average_percentage])

    ws3 = wb.create_sheet(title="Dificuldades Recorrentes")
    h3 = ["Disciplina", "Período", "Estação", "Quesito", "Avaliações", "Aproveitamento (%)"]
    ws3.append(h3)
    for col in range(1, len(h3) + 1):
        ws3.cell(row=1, column=col).fill = header_fill
        ws3.cell(row=1, column=col).font = header_font
    for d in overview.difficult_items:
        ws3.append(
            [
                d.discipline,
                d.academic_term,
                d.station_title,
                d.prompt,
                d.evaluations_count,
                d.average_percentage,
            ]
        )

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()

    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="relatorio_institucional_nde_osce.xlsx"'},
    )
