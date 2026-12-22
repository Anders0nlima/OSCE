from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.exams import _load_exam_for_user
from app.api.v1.stations import _station_to_public
from app.core.database import get_db
from app.core.security import require_roles
from app.models.evaluation import Evaluation
from app.models.exam import Exam, ExamStaff, ExamStatus, ExamStudent
from app.models.station import ChecklistBlock, Station
from app.models.user import User, UserRole
from app.schemas.evaluation import (
    BundleEvaluatedRecord,
    BundleStudentItem,
    EvaluationSyncBatchPayload,
    EvaluationSyncBatchResponse,
    EvaluationSyncItemResult,
    EvaluatorExamBrief,
    EvaluatorStationBrief,
    StationOfflineBundle,
)
from app.services.scoring import calculate_station_max_score, calculate_station_score

router = APIRouter(tags=["Avaliacao em Sala (Mobile)"])


@router.get("/evaluator/exams", response_model=list[EvaluatorExamBrief])
async def list_open_exams_for_evaluator(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> list[EvaluatorExamBrief]:
    """Lista OSCEs abertos com suas estacoes para o avaliador selecionar no celular."""
    stmt = (
        select(Exam)
        .where(Exam.status == ExamStatus.OPEN)
        .options(
            selectinload(Exam.staff_members),
            selectinload(Exam.stations)
            .selectinload(Station.checklist_blocks)
            .selectinload(ChecklistBlock.items),
        )
        .order_by(Exam.exam_date.asc().nullslast(), Exam.created_at.desc())
    )
    exams = (await db.execute(stmt)).scalars().all()

    visible: list[EvaluatorExamBrief] = []
    for exam in exams:
        staff_entry = next(
            (s for s in exam.staff_members if s.user_id == current_user.id), None
        )
        if (
            current_user.role != UserRole.ADMIN
            and exam.created_by_id != current_user.id
            and staff_entry is None
        ):
            continue

        assigned_num = staff_entry.assigned_station_number if staff_entry else None
        station_briefs = [
            EvaluatorStationBrief(
                id=st.id,
                station_number=st.station_number,
                title=st.title,
                scenario=st.scenario,
                clinical_case=st.clinical_case,
                max_score=calculate_station_max_score(st.checklist_blocks),
                is_assigned_to_me=(assigned_num == st.station_number),
            )
            for st in sorted(exam.stations, key=lambda s: s.station_number)
        ]

        visible.append(
            EvaluatorExamBrief(
                id=exam.id,
                title=exam.title,
                academic_term=exam.academic_term,
                discipline=exam.discipline,
                shift=exam.shift,
                station_duration_minutes=exam.station_duration_minutes,
                floor_at_zero=exam.floor_at_zero,
                status=exam.status,
                assigned_station_number=assigned_num,
                stations=station_briefs,
            )
        )

    return visible


@router.get(
    "/evaluator/exams/{exam_id}/stations/{station_id}/bundle",
    response_model=StationOfflineBundle,
)
async def get_station_offline_bundle(
    exam_id: int,
    station_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationOfflineBundle:
    """Entrega o pacote completo da estacao e turma para cache offline no IndexedDB."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    if exam.status not in {ExamStatus.OPEN, ExamStatus.CLOSED}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Esta avaliação ainda não está aberta para aplicação.",
        )

    station_stmt = (
        select(Station)
        .where(Station.id == station_id, Station.exam_id == exam_id)
        .options(
            selectinload(Station.attachments),
            selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items),
        )
    )
    station = (await db.execute(station_stmt)).scalar_one_or_none()
    if station is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Estação não encontrada nesta avaliação.",
        )

    evals_stmt = (
        select(Evaluation)
        .where(Evaluation.exam_id == exam_id, Evaluation.station_id == station_id)
        .options(selectinload(Evaluation.evaluator))
    )
    existing_evals = (await db.execute(evals_stmt)).scalars().all()

    staff_entry = next(
        (s for s in exam.staff_members if s.user_id == current_user.id), None
    )
    assigned_num = staff_entry.assigned_station_number if staff_entry else None

    exam_brief = EvaluatorExamBrief(
        id=exam.id,
        title=exam.title,
        academic_term=exam.academic_term,
        discipline=exam.discipline,
        shift=exam.shift,
        station_duration_minutes=exam.station_duration_minutes,
        floor_at_zero=exam.floor_at_zero,
        status=exam.status,
        assigned_station_number=assigned_num,
        stations=[],
    )

    students = [
        BundleStudentItem(
            id=st.user.id,
            name=st.user.name,
            email=st.user.email,
            registration_number=st.user.registration_number,
        )
        for st in sorted(exam.enrolled_students, key=lambda x: x.user.name.lower())
    ]

    already_evaluated = [
        BundleEvaluatedRecord(
            student_id=ev.student_id,
            evaluator_id=ev.evaluator_id,
            evaluator_name=ev.evaluator.name if ev.evaluator else "Avaliador",
            final_score=ev.final_score,
            evaluated_at=ev.evaluated_at,
            client_uuid=ev.client_uuid,
        )
        for ev in existing_evals
    ]

    return StationOfflineBundle(
        exam=exam_brief,
        station=_station_to_public(station),
        students=students,
        already_evaluated=already_evaluated,
    )


@router.post("/evaluations/sync", response_model=EvaluationSyncBatchResponse)
async def sync_evaluations_batch(
    payload: EvaluationSyncBatchPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> EvaluationSyncBatchResponse:
    """Sincroniza avaliacoes feitas offline em lote com idempotencia e protecao contra duplicidade."""
    results: list[EvaluationSyncItemResult] = []
    exam_cache: dict[int, Exam] = {}
    station_cache: dict[int, Station] = {}

    for item in payload.items:
        # 1. Idempotencia: se client_uuid ja foi gravado antes, retorna sucesso
        by_uuid = (
            await db.execute(
                select(Evaluation).where(Evaluation.client_uuid == item.client_uuid)
            )
        ).scalar_one_or_none()
        if by_uuid is not None:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="already_synced",
                    evaluation_id=by_uuid.id,
                    final_score=by_uuid.final_score,
                    eliminated=by_uuid.eliminated,
                )
            )
            continue

        # 2. Carrega e valida acesso ao OSCE e Estacao
        exam = exam_cache.get(item.exam_id)
        if exam is None:
            exam_stmt = (
                select(Exam)
                .where(Exam.id == item.exam_id)
                .options(
                    selectinload(Exam.staff_members),
                    selectinload(Exam.enrolled_students),
                )
            )
            exam = (await db.execute(exam_stmt)).scalar_one_or_none()
            if exam is not None:
                exam_cache[item.exam_id] = exam

        if exam is None:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="error",
                    detail="OSCE não encontrado.",
                )
            )
            continue

        if exam.status not in {ExamStatus.OPEN, ExamStatus.CLOSED}:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="error",
                    detail=f"OSCE está no status {exam.status.value} e não aceita registros.",
                )
            )
            continue

        is_staff = (
            current_user.role == UserRole.ADMIN
            or exam.created_by_id == current_user.id
            or any(s.user_id == current_user.id for s in exam.staff_members)
        )
        if not is_staff:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="error",
                    detail="Usuário não autorizado nesta avaliação.",
                )
            )
            continue

        if not any(st.user_id == item.student_id for st in exam.enrolled_students):
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="error",
                    detail="Estudante não está inscrito nesta avaliação.",
                )
            )
            continue

        station = station_cache.get(item.station_id)
        if station is None:
            st_stmt = (
                select(Station)
                .where(Station.id == item.station_id, Station.exam_id == item.exam_id)
                .options(selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items))
            )
            station = (await db.execute(st_stmt)).scalar_one_or_none()
            if station is not None:
                station_cache[item.station_id] = station

        if station is None:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="error",
                    detail="Estação não encontrada neste OSCE.",
                )
            )
            continue

        # 3. Protecao contra duplicidade por aluno + estacao
        existing_pair = (
            await db.execute(
                select(Evaluation).where(
                    Evaluation.exam_id == item.exam_id,
                    Evaluation.station_id == item.station_id,
                    Evaluation.student_id == item.student_id,
                )
            )
        ).scalar_one_or_none()
        if existing_pair is not None:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="conflict",
                    evaluation_id=existing_pair.id,
                    final_score=existing_pair.final_score,
                    detail="Este estudante já possui avaliação registrada nesta estação.",
                )
            )
            continue

        # 4. Calculo autoritativo no servidor
        score_res = calculate_station_score(
            blocks=station.checklist_blocks,
            answers=item.answers,
            floor_at_zero=exam.floor_at_zero,
        )

        ev = Evaluation(
            exam_id=item.exam_id,
            station_id=item.station_id,
            student_id=item.student_id,
            evaluator_id=current_user.id,
            client_uuid=item.client_uuid,
            raw_answers=dict(item.answers),
            current_answers=dict(item.answers),
            raw_score=score_res.raw_score,
            final_score=score_res.final_score,
            eliminated=score_res.eliminated,
            student_feedback=item.student_feedback.strip() if item.student_feedback else None,
            internal_note=item.internal_note.strip() if item.internal_note else None,
            evaluated_at=item.evaluated_at,
            synced_at=datetime.now(UTC),
        )
        try:
            async with db.begin_nested():
                db.add(ev)
                await db.flush()
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="synced",
                    evaluation_id=ev.id,
                    final_score=ev.final_score,
                    eliminated=ev.eliminated,
                )
            )
        except IntegrityError:
            results.append(
                EvaluationSyncItemResult(
                    client_uuid=item.client_uuid,
                    status="conflict",
                    detail="Conflito de concorrência: estudante já avaliado nesta estação.",
                )
            )

    await db.commit()
    return EvaluationSyncBatchResponse(results=results)
