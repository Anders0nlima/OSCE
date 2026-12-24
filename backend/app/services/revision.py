from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.audit_log import AuditLog
from app.models.evaluation import Evaluation
from app.models.exam import Exam, ExamStudent, StudentExamStatus
from app.models.station import ChecklistBlock, ChecklistItem, Station
from app.models.user import User
from app.schemas.conference import (
    AdjustEvaluationPayload,
    AnnulItemPayload,
    ConferenceCell,
    ConferenceStationInfo,
    ConferenceStudentRow,
    ConferenceSummary,
    ExamConferenceResponse,
    UpdateItemScoringPayload,
)
from app.services.scoring import (
    calculate_final_exam_score,
    calculate_station_max_score,
    calculate_station_score,
)


async def load_exam_full_for_conference(db: AsyncSession, exam_id: int) -> Exam | None:
    """Carrega exame com turma, estacoes, blocos e itens para conferencia e revisao."""
    stmt = (
        select(Exam)
        .where(Exam.id == exam_id)
        .options(
            selectinload(Exam.enrolled_students).selectinload(ExamStudent.user),
            selectinload(Exam.stations)
            .selectinload(Station.checklist_blocks)
            .selectinload(ChecklistBlock.items),
        )
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def recalculate_station_evaluations(
    db: AsyncSession,
    exam: Exam,
    station: Station,
) -> int:
    """Recalcula final_score e eliminated a partir de current_answers preservando raw_answers."""
    evals = (
        await db.execute(
            select(Evaluation).where(
                Evaluation.exam_id == exam.id, Evaluation.station_id == station.id
            )
        )
    ).scalars().all()

    for ev in evals:
        score_res = calculate_station_score(
            blocks=station.checklist_blocks,
            answers=ev.current_answers or {},
            floor_at_zero=exam.floor_at_zero,
        )
        ev.final_score = score_res.final_score
        ev.eliminated = score_res.eliminated

    return len(evals)


async def build_conference_data(
    db: AsyncSession,
    exam: Exam,
) -> ExamConferenceResponse:
    """Monta a matriz Alunos x Estacoes e consolida as notas finais conforme a regra da prova."""
    stations_sorted = sorted(exam.stations, key=lambda s: s.station_number)
    students_sorted = sorted(exam.enrolled_students, key=lambda st: st.user.name.lower())

    evals = (
        (
            await db.execute(
                select(Evaluation)
                .where(Evaluation.exam_id == exam.id)
                .options(selectinload(Evaluation.evaluator))
            )
        )
        .scalars()
        .all()
    )

    eval_map: dict[tuple[int, int], Evaluation] = {
        (ev.student_id, ev.station_id): ev for ev in evals
    }

    station_max_scores = [calculate_station_max_score(st.checklist_blocks) for st in stations_sorted]
    station_weights = [st.weight for st in stations_sorted]

    station_eval_counts = {st.id: 0 for st in stations_sorted}
    for ev in evals:
        if ev.station_id in station_eval_counts:
            station_eval_counts[ev.station_id] += 1

    station_infos = [
        ConferenceStationInfo(
            id=st.id,
            station_number=st.station_number,
            title=st.title,
            max_score=max_s,
            weight=st.weight,
            evaluated_count=station_eval_counts[st.id],
        )
        for st, max_s in zip(stations_sorted, station_max_scores)
    ]

    rows: list[ConferenceStudentRow] = []
    evaluated_cells = 0
    pending_cells = 0
    absent_students = 0
    final_grades_present: list[float] = []

    for stu in students_sorted:
        if stu.status == StudentExamStatus.ABSENT:
            absent_students += 1

        cells: list[ConferenceCell] = []
        student_station_scores: list[float] = []

        for st in stations_sorted:
            ev = eval_map.get((stu.user_id, st.id))
            if ev is not None:
                evaluated_cells += 1
                student_station_scores.append(ev.final_score)
                cells.append(
                    ConferenceCell(
                        station_id=st.id,
                        evaluation_id=ev.id,
                        cell_status="EVALUATED",
                        raw_score=ev.raw_score,
                        final_score=ev.final_score,
                        eliminated=ev.eliminated,
                        evaluator_name=ev.evaluator.name if ev.evaluator else None,
                        evaluated_at=ev.evaluated_at,
                        raw_answers=dict(ev.raw_answers or {}),
                        current_answers=dict(ev.current_answers or {}),
                        student_feedback=ev.student_feedback,
                        internal_note=ev.internal_note,
                    )
                )
            elif stu.status == StudentExamStatus.ABSENT:
                student_station_scores.append(0.0)
                cells.append(
                    ConferenceCell(
                        station_id=st.id,
                        cell_status="ABSENT",
                    )
                )
            else:
                pending_cells += 1
                student_station_scores.append(0.0)
                cells.append(
                    ConferenceCell(
                        station_id=st.id,
                        cell_status="PENDING",
                    )
                )

        total_score = round(sum(student_station_scores), 4)
        final_grade = calculate_final_exam_score(
            station_scores=student_station_scores,
            station_weights=station_weights,
            station_max_scores=station_max_scores,
            grading_rule=exam.grading_rule,
            target_scale=exam.target_scale,
        )
        if stu.status != StudentExamStatus.ABSENT:
            final_grades_present.append(final_grade)

        rows.append(
            ConferenceStudentRow(
                student_id=stu.user_id,
                name=stu.user.name,
                email=stu.user.email,
                registration_number=stu.user.registration_number,
                student_status=stu.status,
                cells=cells,
                total_score=total_score,
                final_grade=final_grade,
            )
        )

    avg_grade = (
        round(sum(final_grades_present) / len(final_grades_present), 4)
        if final_grades_present
        else 0.0
    )

    summary = ConferenceSummary(
        total_students=len(students_sorted),
        absent_students=absent_students,
        total_cells=len(students_sorted) * len(stations_sorted),
        evaluated_cells=evaluated_cells,
        pending_cells=pending_cells,
        average_final_grade=avg_grade,
    )

    return ExamConferenceResponse(
        exam_id=exam.id,
        title=exam.title,
        academic_term=exam.academic_term,
        discipline=exam.discipline,
        shift=exam.shift,
        status=exam.status,
        grading_rule=exam.grading_rule,
        target_scale=exam.target_scale,
        floor_at_zero=exam.floor_at_zero,
        stations=station_infos,
        rows=rows,
        summary=summary,
    )


def _find_station_and_item(
    exam: Exam, station_id: int, item_id: int
) -> tuple[Station, ChecklistBlock, ChecklistItem]:
    station = next((s for s in exam.stations if s.id == station_id), None)
    if station is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estação não encontrada neste OSCE."
        )
    for blk in station.checklist_blocks:
        for item in blk.items:
            if item.id == item_id:
                return station, blk, item
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Item do checklist não encontrado."
    )


async def apply_annul_item(
    db: AsyncSession,
    exam: Exam,
    actor: User,
    payload: AnnulItemPayload,
) -> int:
    station, _blk, item = _find_station_and_item(exam, payload.station_id, payload.item_id)
    prev_state = {
        "is_annulled": item.is_annulled,
        "mode": "active" if not item.is_annulled else "annulled",
    }

    evals = (
        await db.execute(
            select(Evaluation).where(
                Evaluation.exam_id == exam.id, Evaluation.station_id == station.id
            )
        )
    ).scalars().all()

    item_key = str(item.id)
    if payload.mode == "REMOVE_FROM_TOTAL":
        item.is_annulled = True
    elif payload.mode == "GRANT_FULL_POINTS":
        item.is_annulled = False
        best_opt = max(item.options, key=lambda o: float(o.get("points", 0.0)))
        for ev in evals:
            answers = dict(ev.current_answers or {})
            answers[item_key] = best_opt["id"]
            ev.current_answers = answers
    elif payload.mode == "RESTORE":
        item.is_annulled = False
        for ev in evals:
            answers = dict(ev.current_answers or {})
            raw = ev.raw_answers or {}
            if item_key in raw:
                answers[item_key] = raw[item_key]
            else:
                answers.pop(item_key, None)
            ev.current_answers = answers

    await db.flush()
    affected = await recalculate_station_evaluations(db, exam, station)

    db.add(
        AuditLog(
            exam_id=exam.id,
            station_id=station.id,
            actor_user_id=actor.id,
            action=f"ITEM_{payload.mode}",
            target_label=f"Estação {station.station_number} · {item.prompt[:100]}",
            justification=payload.justification.strip(),
            previous_value=prev_state,
            new_value={"is_annulled": item.is_annulled, "mode": payload.mode},
            affected_count=affected,
        )
    )
    await db.commit()
    return affected


async def apply_update_item_scoring(
    db: AsyncSession,
    exam: Exam,
    actor: User,
    payload: UpdateItemScoringPayload,
) -> int:
    station, block, item = _find_station_and_item(exam, payload.station_id, payload.item_id)

    option_ids = [opt.id for opt in payload.options]
    if len(set(option_ids)) != len(option_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="As opções precisam ter IDs únicos.",
        )
    if payload.eliminatory_option_id and payload.eliminatory_option_id not in option_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Opção eliminatória inválida para este item.",
        )

    prev_val = {
        "options": item.options,
        "eliminatory_option_id": item.eliminatory_option_id,
        "block_max_score": block.max_score,
    }

    item.options = [opt.model_dump() for opt in payload.options]
    item.eliminatory_option_id = payload.eliminatory_option_id
    if payload.update_block_max_score:
        block.max_score = payload.block_max_score

    await db.flush()
    affected = await recalculate_station_evaluations(db, exam, station)

    new_val = {
        "options": item.options,
        "eliminatory_option_id": item.eliminatory_option_id,
        "block_max_score": block.max_score,
    }

    db.add(
        AuditLog(
            exam_id=exam.id,
            station_id=station.id,
            actor_user_id=actor.id,
            action="UPDATE_ITEM_SCORING",
            target_label=f"Estação {station.station_number} · {item.prompt[:100]}",
            justification=payload.justification.strip(),
            previous_value=prev_val,
            new_value=new_val,
            affected_count=affected,
        )
    )
    await db.commit()
    return affected


async def apply_adjust_evaluation(
    db: AsyncSession,
    exam: Exam,
    evaluation_id: int,
    actor: User,
    payload: AdjustEvaluationPayload,
) -> Evaluation:
    ev = (
        await db.execute(
            select(Evaluation)
            .where(Evaluation.id == evaluation_id, Evaluation.exam_id == exam.id)
            .options(selectinload(Evaluation.student))
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Avaliação não encontrada neste OSCE."
        )

    station = next((s for s in exam.stations if s.id == ev.station_id), None)
    if station is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estação da avaliação não encontrada."
        )

    prev_val = {
        "current_answers": ev.current_answers,
        "final_score": ev.final_score,
        "eliminated": ev.eliminated,
        "student_feedback": ev.student_feedback,
        "internal_note": ev.internal_note,
    }

    ev.current_answers = dict(payload.current_answers)
    if payload.student_feedback is not None:
        ev.student_feedback = payload.student_feedback.strip() or None
    if payload.internal_note is not None:
        ev.internal_note = payload.internal_note.strip() or None

    score_res = calculate_station_score(
        blocks=station.checklist_blocks,
        answers=ev.current_answers,
        floor_at_zero=exam.floor_at_zero,
    )
    ev.final_score = score_res.final_score
    ev.eliminated = score_res.eliminated

    student_name = ev.student.name if ev.student else f"Estudante #{ev.student_id}"
    db.add(
        AuditLog(
            exam_id=exam.id,
            station_id=station.id,
            evaluation_id=ev.id,
            actor_user_id=actor.id,
            action="ADJUST_INDIVIDUAL_EVALUATION",
            target_label=f"Estação {station.station_number} · {student_name}",
            justification=payload.justification.strip(),
            previous_value=prev_val,
            new_value={
                "current_answers": ev.current_answers,
                "final_score": ev.final_score,
                "eliminated": ev.eliminated,
                "student_feedback": ev.student_feedback,
                "internal_note": ev.internal_note,
            },
            affected_count=1,
        )
    )
    await db.commit()
    await db.refresh(ev)
    return ev
