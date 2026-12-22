from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import require_roles
from app.models.evaluation import Evaluation
from app.models.exam import (
    Exam,
    ExamShift,
    ExamStaff,
    ExamStatus,
    ExamStudent,
    StaffRole,
    StudentExamStatus,
)
from app.models.station import ChecklistBlock, Station
from app.models.user import User, UserRole
from app.schemas.exam import (
    ExamCreatePayload,
    ExamDetail,
    ExamStaffPayload,
    ExamStaffPublic,
    ExamStudentPublic,
    ExamStudentsEnrollPayload,
    ExamSummary,
    ExamUpdatePayload,
)
from app.schemas.station import ExamReadinessResponse, ReadinessIssue
from app.schemas.user import UserImportResult
from app.services.user_import import process_user_import

router = APIRouter(prefix="/exams", tags=["Avaliacoes (OSCE)"])


def _to_summary(exam: Exam) -> ExamSummary:
    return ExamSummary(
        id=exam.id,
        title=exam.title,
        academic_term=exam.academic_term,
        discipline=exam.discipline,
        semester=exam.semester,
        exam_date=exam.exam_date,
        shift=exam.shift,
        station_duration_minutes=exam.station_duration_minutes,
        grading_rule=exam.grading_rule,
        target_scale=exam.target_scale,
        floor_at_zero=exam.floor_at_zero,
        status=exam.status,
        created_by_id=exam.created_by_id,
        created_at=exam.created_at,
        updated_at=exam.updated_at,
        staff_count=len(exam.staff_members),
        students_count=len(exam.enrolled_students),
        stations_count=len(exam.stations),
    )


def _to_detail(exam: Exam) -> ExamDetail:
    staff_sorted = sorted(
        exam.staff_members,
        key=lambda s: (
            0 if s.staff_role == StaffRole.COORDINATOR else 1,
            s.assigned_station_number or 999,
            s.user.name.lower(),
        ),
    )
    students_sorted = sorted(exam.enrolled_students, key=lambda st: st.user.name.lower())
    return ExamDetail(
        **_to_summary(exam).model_dump(),
        staff_members=[ExamStaffPublic.model_validate(s) for s in staff_sorted],
        enrolled_students=[ExamStudentPublic.model_validate(st) for st in students_sorted],
    )


async def _load_exam_for_user(
    exam_id: int,
    current_user: User,
    db: AsyncSession,
    require_edit: bool = False,
) -> Exam:
    stmt = (
        select(Exam)
        .where(Exam.id == exam_id)
        .options(
            selectinload(Exam.staff_members).selectinload(ExamStaff.user),
            selectinload(Exam.enrolled_students).selectinload(ExamStudent.user),
            selectinload(Exam.stations)
            .selectinload(Station.checklist_blocks)
            .selectinload(ChecklistBlock.items),
        )
        .execution_options(populate_existing=True)
    )
    exam = (await db.execute(stmt)).scalar_one_or_none()
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OSCE não encontrado.")

    if current_user.role == UserRole.ADMIN:
        return exam

    staff_entry = next((s for s in exam.staff_members if s.user_id == current_user.id), None)
    is_creator = exam.created_by_id == current_user.id
    if not is_creator and staff_entry is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Você não participa desta avaliação.",
        )

    if require_edit:
        can_edit = is_creator or (
            staff_entry is not None
            and staff_entry.staff_role in {StaffRole.COORDINATOR, StaffRole.EDITOR}
        )
        if not can_edit:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas coordenadores ou editores podem alterar este OSCE.",
            )

    return exam


@router.get("", response_model=list[ExamSummary])
async def list_exams(
    academic_term: str | None = Query(default=None),
    shift: ExamShift | None = Query(default=None),
    status_filter: ExamStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> list[ExamSummary]:
    """Lista os OSCEs visiveis ao professor ou administrador."""
    stmt = (
        select(Exam)
        .options(
            selectinload(Exam.staff_members),
            selectinload(Exam.enrolled_students),
            selectinload(Exam.stations),
        )
        .order_by(Exam.created_at.desc())
    )

    if academic_term:
        stmt = stmt.where(Exam.academic_term == academic_term.strip())
    if shift:
        stmt = stmt.where(Exam.shift == shift)
    if status_filter:
        stmt = stmt.where(Exam.status == status_filter)

    exams = (await db.execute(stmt)).scalars().all()
    if current_user.role != UserRole.ADMIN:
        exams = [
            e
            for e in exams
            if e.created_by_id == current_user.id
            or any(s.user_id == current_user.id for s in e.staff_members)
        ]

    return [_to_summary(e) for e in exams]


@router.post("", response_model=ExamDetail, status_code=status.HTTP_201_CREATED)
async def create_exam(
    payload: ExamCreatePayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Cria um novo OSCE em modo rascunho e vincula o criador como Coordenador."""
    exam = Exam(
        title=payload.title.strip(),
        academic_term=payload.academic_term.strip(),
        discipline=payload.discipline.strip(),
        semester=payload.semester.strip() if payload.semester else None,
        exam_date=payload.exam_date,
        shift=payload.shift,
        station_duration_minutes=payload.station_duration_minutes,
        grading_rule=payload.grading_rule,
        target_scale=payload.target_scale,
        floor_at_zero=payload.floor_at_zero,
        status=ExamStatus.DRAFT,
        created_by_id=current_user.id,
    )
    db.add(exam)
    await db.flush()

    creator_staff = ExamStaff(
        exam_id=exam.id,
        user_id=current_user.id,
        staff_role=StaffRole.COORDINATOR,
    )
    db.add(creator_staff)
    await db.commit()

    loaded = await _load_exam_for_user(exam.id, current_user, db)
    return _to_detail(loaded)


@router.get("/{exam_id}", response_model=ExamDetail)
async def get_exam_detail(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Retorna os dados completos de um OSCE, sua equipe docente e turma vinculada."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    return _to_detail(exam)


@router.patch("/{exam_id}", response_model=ExamDetail)
async def update_exam(
    exam_id: int,
    payload: ExamUpdatePayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Atualiza os dados basicos e regras de nota do OSCE (salvamento em rascunho)."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(exam, field, value)

    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_exam(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Exclui um OSCE que ainda esteja em rascunho."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente avaliações em rascunho podem ser excluídas.",
        )
    await db.delete(exam)
    await db.commit()


@router.post("/{exam_id}/staff", response_model=ExamDetail)
async def upsert_exam_staff(
    exam_id: int,
    payload: ExamStaffPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Vincula ou atualiza um docente/avaliador na equipe do OSCE."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)

    target_user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if target_user is None or not target_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Docente não encontrado ou inativo.",
        )
    if target_user.role not in {UserRole.PROFESSOR, UserRole.ADMIN}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Apenas usuários com perfil Professor ou Administrador podem compor a equipe docente.",
        )

    existing = next((s for s in exam.staff_members if s.user_id == payload.user_id), None)
    if existing is None:
        db.add(
            ExamStaff(
                exam_id=exam.id,
                user_id=payload.user_id,
                staff_role=payload.staff_role,
                assigned_station_number=payload.assigned_station_number,
            )
        )
    else:
        if (
            existing.staff_role == StaffRole.COORDINATOR
            and payload.staff_role != StaffRole.COORDINATOR
            and sum(1 for s in exam.staff_members if s.staff_role == StaffRole.COORDINATOR) <= 1
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O OSCE precisa manter pelo menos um Coordenador.",
            )
        existing.staff_role = payload.staff_role
        existing.assigned_station_number = payload.assigned_station_number

    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


@router.delete("/{exam_id}/staff/{user_id}", response_model=ExamDetail)
async def remove_exam_staff(
    exam_id: int,
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Remove um docente da equipe do OSCE."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    target = next((s for s in exam.staff_members if s.user_id == user_id), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Docente não faz parte desta avaliação.",
        )

    if (
        target.staff_role == StaffRole.COORDINATOR
        and sum(1 for s in exam.staff_members if s.staff_role == StaffRole.COORDINATOR) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é possível remover o único Coordenador do OSCE.",
        )

    await db.delete(target)
    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


def _evaluate_exam_readiness(exam: Exam) -> ExamReadinessResponse:
    issues: list[ReadinessIssue] = []

    if len(exam.enrolled_students) == 0:
        issues.append(
            ReadinessIssue(
                step="students",
                message="Nenhum estudante vinculado à turma (Etapa 3).",
            )
        )

    if len(exam.stations) == 0:
        issues.append(
            ReadinessIssue(
                step="stations",
                message="Nenhuma estação cadastrada na avaliação (Etapa 4).",
            )
        )
    else:
        assigned_stations = {
            s.assigned_station_number
            for s in exam.staff_members
            if s.assigned_station_number is not None
        }
        for st in sorted(exam.stations, key=lambda x: x.station_number):
            item_count = sum(len(blk.items) for blk in st.checklist_blocks)
            if item_count == 0:
                issues.append(
                    ReadinessIssue(
                        step="stations",
                        message=f"Estação {st.station_number} ({st.title}) está sem checklist preenchido (Etapa 4).",
                    )
                )
            if st.station_number not in assigned_stations:
                issues.append(
                    ReadinessIssue(
                        step="staff",
                        message=f"Estação {st.station_number} ({st.title}) está sem avaliador alocado na Etapa 2.",
                    )
                )

    return ExamReadinessResponse(
        exam_id=exam.id,
        is_ready=len(issues) == 0,
        stations_count=len(exam.stations),
        students_count=len(exam.enrolled_students),
        staff_count=len(exam.staff_members),
        issues=issues,
    )


@router.get("/{exam_id}/readiness", response_model=ExamReadinessResponse)
async def check_exam_readiness(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamReadinessResponse:
    """Verifica todas as pre-condicoes obrigatorias antes de abrir o OSCE."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    return _evaluate_exam_readiness(exam)


@router.post("/{exam_id}/open", response_model=ExamDetail)
async def open_exam(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Trava de seguranca: abre a prova para aplicacao somente se estiver 100% pronta."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A prova já está no status {exam.status.value}.",
        )

    readiness = _evaluate_exam_readiness(exam)
    if not readiness.is_ready:
        summary = "; ".join(issue.message for issue in readiness.issues)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Não é possível abrir a prova: {summary}",
        )

    exam.status = ExamStatus.OPEN
    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


@router.post("/{exam_id}/back-to-draft", response_model=ExamDetail)
async def reopen_exam_as_draft(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Retorna uma prova aberta para rascunho (permitido enquanto nao houver avaliacoes)."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente provas abertas podem retornar para rascunho.",
        )

    has_evals = (
        await db.execute(select(Evaluation.id).where(Evaluation.exam_id == exam_id).limit(1))
    ).scalar_one_or_none()
    if has_evals is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é possível retornar para rascunho pois já existem avaliações registradas.",
        )

    exam.status = ExamStatus.DRAFT
    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


@router.post("/{exam_id}/students", response_model=ExamDetail)
async def enroll_existing_students(
    exam_id: int,
    payload: ExamStudentsEnrollPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Vincula estudantes ja cadastrados na base ao OSCE sem duplicidade."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)

    requested_ids = list(dict.fromkeys(payload.user_ids))
    users = (
        await db.execute(select(User).where(User.id.in_(requested_ids)))
    ).scalars().all()
    if len(users) != len(requested_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Um ou mais estudantes informados não foram encontrados.",
        )

    non_students = [u.email for u in users if u.role != UserRole.STUDENT]
    if non_students:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Apenas usuários com perfil Estudante podem ser inscritos na turma ({', '.join(non_students)}).",
        )

    already_enrolled = {st.user_id for st in exam.enrolled_students}
    for user in users:
        if user.id not in already_enrolled:
            db.add(
                ExamStudent(
                    exam_id=exam.id,
                    user_id=user.id,
                    status=StudentExamStatus.ENROLLED,
                )
            )

    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


@router.post("/{exam_id}/students/import", response_model=UserImportResult)
async def import_students_into_exam(
    exam_id: int,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=False),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> UserImportResult:
    """Importa planilha da turma, reaproveita IDs existentes e inscreve no OSCE."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    content = await file.read()

    result, processed_users = await process_user_import(
        db=db,
        file_bytes=content,
        filename=file.filename or "",
        default_role=UserRole.STUDENT,
        allow_role_override=False,
        dry_run=dry_run,
    )

    if not dry_run:
        already_enrolled = {st.user_id for st in exam.enrolled_students}
        enrolled_now = 0
        for user in processed_users:
            if user.role != UserRole.STUDENT:
                continue
            if user.id not in already_enrolled:
                db.add(
                    ExamStudent(
                        exam_id=exam.id,
                        user_id=user.id,
                        status=StudentExamStatus.ENROLLED,
                    )
                )
                already_enrolled.add(user.id)
                enrolled_now += 1
        await db.commit()
        result.enrolled_count = enrolled_now

    return result


@router.delete("/{exam_id}/students/{user_id}", response_model=ExamDetail)
async def remove_exam_student(
    exam_id: int,
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Remove um estudante da turma de um OSCE em rascunho."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente avaliações em rascunho permitem remover estudantes da turma.",
        )

    target = next((st for st in exam.enrolled_students if st.user_id == user_id), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Estudante não está vinculado a esta avaliação.",
        )

    await db.delete(target)
    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


def _evaluate_exam_readiness(exam: Exam) -> ExamReadinessResponse:
    issues: list[ReadinessIssue] = []

    if len(exam.enrolled_students) == 0:
        issues.append(
            ReadinessIssue(
                step="students",
                message="Nenhum estudante vinculado à turma (Etapa 3).",
            )
        )

    if len(exam.stations) == 0:
        issues.append(
            ReadinessIssue(
                step="stations",
                message="Nenhuma estação cadastrada na avaliação (Etapa 4).",
            )
        )
    else:
        assigned_stations = {
            s.assigned_station_number
            for s in exam.staff_members
            if s.assigned_station_number is not None
        }
        for st in sorted(exam.stations, key=lambda x: x.station_number):
            item_count = sum(len(blk.items) for blk in st.checklist_blocks)
            if item_count == 0:
                issues.append(
                    ReadinessIssue(
                        step="stations",
                        message=f"Estação {st.station_number} ({st.title}) está sem checklist preenchido (Etapa 4).",
                    )
                )
            if st.station_number not in assigned_stations:
                issues.append(
                    ReadinessIssue(
                        step="staff",
                        message=f"Estação {st.station_number} ({st.title}) está sem avaliador alocado na Etapa 2.",
                    )
                )

    return ExamReadinessResponse(
        exam_id=exam.id,
        is_ready=len(issues) == 0,
        stations_count=len(exam.stations),
        students_count=len(exam.enrolled_students),
        staff_count=len(exam.staff_members),
        issues=issues,
    )


@router.get("/{exam_id}/readiness", response_model=ExamReadinessResponse)
async def check_exam_readiness(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamReadinessResponse:
    """Verifica todas as pre-condicoes obrigatorias antes de abrir o OSCE."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    return _evaluate_exam_readiness(exam)


@router.post("/{exam_id}/open", response_model=ExamDetail)
async def open_exam(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Trava de seguranca: abre a prova para aplicacao somente se estiver 100% pronta."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A prova já está no status {exam.status.value}.",
        )

    readiness = _evaluate_exam_readiness(exam)
    if not readiness.is_ready:
        summary = "; ".join(issue.message for issue in readiness.issues)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Não é possível abrir a prova: {summary}",
        )

    exam.status = ExamStatus.OPEN
    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)


@router.post("/{exam_id}/back-to-draft", response_model=ExamDetail)
async def reopen_exam_as_draft(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamDetail:
    """Retorna uma prova aberta para rascunho (permitido enquanto nao houver avaliacoes)."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente provas abertas podem retornar para rascunho.",
        )

    has_evals = (
        await db.execute(select(Evaluation.id).where(Evaluation.exam_id == exam_id).limit(1))
    ).scalar_one_or_none()
    if has_evals is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é possível retornar para rascunho pois já existem avaliações registradas.",
        )

    exam.status = ExamStatus.DRAFT
    await db.commit()
    reloaded = await _load_exam_for_user(exam_id, current_user, db)
    return _to_detail(reloaded)
