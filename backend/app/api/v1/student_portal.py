from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import require_roles
from app.models.evaluation import Evaluation
from app.models.exam import Exam, ExamStatus, ExamStudent, StudentExamStatus
from app.models.station import ChecklistBlock, Station
from app.models.user import User, UserRole
from app.schemas.station import ChecklistOptionSchema
from app.schemas.student_portal import (
    StudentExamBulletin,
    StudentExamSummary,
    StudentMirrorBlock,
    StudentMirrorItem,
    StudentStationBulletin,
)
from app.services.scoring import calculate_final_exam_score, calculate_station_max_score

router = APIRouter(prefix="/student", tags=["Portal do Estudante"])


def _compute_student_exam_totals(
    exam: Exam,
    evals_by_station: dict[int, Evaluation],
) -> tuple[float, float]:
    stations_sorted = sorted(exam.stations, key=lambda s: s.station_number)
    station_scores: list[float] = []
    station_weights: list[float] = []
    station_max_scores: list[float] = []

    for st in stations_sorted:
        ev = evals_by_station.get(st.id)
        station_scores.append(ev.final_score if ev is not None else 0.0)
        station_weights.append(st.weight)
        station_max_scores.append(calculate_station_max_score(st.checklist_blocks))

    total_score = round(sum(station_scores), 4)
    final_grade = calculate_final_exam_score(
        station_scores=station_scores,
        station_weights=station_weights,
        station_max_scores=station_max_scores,
        grading_rule=exam.grading_rule,
        target_scale=exam.target_scale,
    )
    return total_score, final_grade


@router.get("/exams", response_model=list[StudentExamSummary])
async def list_student_published_exams(
    current_user: User = Depends(require_roles(UserRole.STUDENT, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[StudentExamSummary]:
    """Lista apenas os OSCEs ja liberados (PUBLISHED) nos quais o estudante participou."""
    stmt = (
        select(ExamStudent)
        .join(Exam, Exam.id == ExamStudent.exam_id)
        .where(
            ExamStudent.user_id == current_user.id,
            Exam.status == ExamStatus.PUBLISHED,
        )
        .options(
            selectinload(ExamStudent.exam)
            .selectinload(Exam.stations)
            .selectinload(Station.checklist_blocks)
            .selectinload(ChecklistBlock.items)
        )
        .order_by(Exam.exam_date.desc().nullslast(), Exam.created_at.desc())
    )
    enrollments = (await db.execute(stmt)).scalars().all()
    if not enrollments:
        return []

    exam_ids = [enr.exam_id for enr in enrollments]
    evals = (
        await db.execute(
            select(Evaluation).where(
                Evaluation.student_id == current_user.id,
                Evaluation.exam_id.in_(exam_ids),
            )
        )
    ).scalars().all()
    eval_lookup: dict[tuple[int, int], Evaluation] = {
        (ev.exam_id, ev.station_id): ev for ev in evals
    }

    summaries: list[StudentExamSummary] = []
    for enr in enrollments:
        exam = enr.exam
        by_station = {
            st.id: eval_lookup[(exam.id, st.id)]
            for st in exam.stations
            if (exam.id, st.id) in eval_lookup
        }
        total_score, final_grade = _compute_student_exam_totals(exam, by_station)
        summaries.append(
            StudentExamSummary(
                exam_id=exam.id,
                title=exam.title,
                academic_term=exam.academic_term,
                discipline=exam.discipline,
                semester=exam.semester,
                exam_date=exam.exam_date,
                shift=exam.shift,
                grading_rule=exam.grading_rule,
                target_scale=exam.target_scale,
                student_status=enr.status,
                stations_count=len(exam.stations),
                total_score=total_score,
                final_grade=final_grade,
            )
        )
    return summaries


@router.get("/exams/{exam_id}", response_model=StudentExamBulletin)
async def get_student_exam_bulletin(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.STUDENT, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> StudentExamBulletin:
    """Retorna o boletim detalhado e espelho do checklist (somente se PUBLISHED)."""
    enrollment = (
        await db.execute(
            select(ExamStudent)
            .where(
                ExamStudent.exam_id == exam_id,
                ExamStudent.user_id == current_user.id,
            )
            .options(
                selectinload(ExamStudent.exam)
                .selectinload(Exam.stations)
                .selectinload(Station.checklist_blocks)
                .selectinload(ChecklistBlock.items)
            )
        )
    ).scalar_one_or_none()

    if enrollment is None or enrollment.exam.status != ExamStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Resultado ainda não liberado ou avaliação não disponível para seu usuário.",
        )

    exam = enrollment.exam
    evals = (
        await db.execute(
            select(Evaluation).where(
                Evaluation.exam_id == exam_id,
                Evaluation.student_id == current_user.id,
            )
        )
    ).scalars().all()
    evals_by_station = {ev.station_id: ev for ev in evals}

    total_score, final_grade = _compute_student_exam_totals(exam, evals_by_station)

    stations_bulletin: list[StudentStationBulletin] = []
    for st in sorted(exam.stations, key=lambda s: s.station_number):
        ev = evals_by_station.get(st.id)
        answers = (ev.current_answers or {}) if ev is not None else {}

        mirror_blocks: list[StudentMirrorBlock] = []
        for blk in sorted(st.checklist_blocks, key=lambda b: b.order_index):
            mirror_items: list[StudentMirrorItem] = []
            for item in sorted(blk.items, key=lambda i: i.order_index):
                opts = [ChecklistOptionSchema(**o) for o in (item.options or [])]
                best_opt = max(opts, key=lambda o: o.points) if opts else None

                selected_id = answers.get(str(item.id))
                selected_opt = next((o for o in opts if o.id == selected_id), None)

                if item.is_annulled:
                    sel_label = "Item anulado"
                    sel_pts = 0.0
                elif selected_opt is not None:
                    sel_label = selected_opt.label
                    sel_pts = selected_opt.points
                elif enrollment.status == StudentExamStatus.ABSENT:
                    sel_label = "Ausente"
                    sel_pts = 0.0
                else:
                    sel_label = "Não pontuado / Em branco"
                    sel_pts = 0.0

                mirror_items.append(
                    StudentMirrorItem(
                        item_id=item.id,
                        prompt=item.prompt,
                        description=item.description,
                        evaluated_by_actor=item.evaluated_by_actor,
                        is_annulled=item.is_annulled,
                        expected_label=best_opt.label if best_opt else "",
                        expected_points=best_opt.points if best_opt else 0.0,
                        selected_option_id=selected_id,
                        selected_label=sel_label,
                        selected_points=sel_pts,
                        options=opts,
                    )
                )

            mirror_blocks.append(
                StudentMirrorBlock(
                    block_id=blk.id,
                    title=blk.title,
                    max_score=blk.max_score,
                    items=mirror_items,
                )
            )

        stations_bulletin.append(
            StudentStationBulletin(
                station_id=st.id,
                station_number=st.station_number,
                title=st.title,
                major_area=st.major_area,
                competency=st.competency,
                clinical_case=st.clinical_case,
                max_score=calculate_station_max_score(st.checklist_blocks),
                evaluated=ev is not None,
                final_score=ev.final_score if ev is not None else 0.0,
                eliminated=ev.eliminated if ev is not None else False,
                evaluated_at=ev.evaluated_at if ev is not None else None,
                # Nunca expor internal_note ao estudante!
                student_feedback=ev.student_feedback if ev is not None else None,
                blocks=mirror_blocks,
            )
        )

    return StudentExamBulletin(
        exam_id=exam.id,
        title=exam.title,
        academic_term=exam.academic_term,
        discipline=exam.discipline,
        semester=exam.semester,
        exam_date=exam.exam_date,
        shift=exam.shift,
        grading_rule=exam.grading_rule,
        target_scale=exam.target_scale,
        student_status=enrollment.status,
        stations_count=len(exam.stations),
        total_score=total_score,
        final_grade=final_grade,
        stations=stations_bulletin,
    )
