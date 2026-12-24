from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.exams import _load_exam_for_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.email import send_results_published_email
from app.core.security import require_roles
from app.models.audit_log import AuditLog
from app.models.evaluation import Evaluation
from app.models.exam import ExamStatus
from app.models.station import ChecklistBlock, Station
from app.models.user import User, UserRole
from app.schemas.conference import (
    AdjustEvaluationPayload,
    AnnulItemPayload,
    AuditLogPublic,
    ExamConferenceResponse,
    ImpactedEvaluationItem,
    RevisionActionResponse,
    StudentAbsencePayload,
    UpdateItemScoringPayload,
)
from app.schemas.student_portal import PublishExamResponse
from app.services.excel_export import build_conference_excel
from app.services.pdf_kit import (
    PRINT_SECTIONS_ALL,
    build_print_kit_pdf,
    render_print_kit_html,
)
from app.services.revision import (
    apply_adjust_evaluation,
    apply_annul_item,
    apply_update_item_scoring,
    build_conference_data,
    load_exam_full_for_conference,
)

router = APIRouter(tags=["Conferencia, Revisao e Exportacao"])


@router.get("/exams/{exam_id}/conference", response_model=ExamConferenceResponse)
async def get_exam_conference(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamConferenceResponse:
    """Retorna a matriz Alunos x Estacoes e notas consolidadas do OSCE."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    return await build_conference_data(db, exam)


@router.post("/exams/{exam_id}/close", response_model=ExamConferenceResponse)
async def close_exam_application(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamConferenceResponse:
    """Encerra a aplicacao em sala (OPEN -> CLOSED) para conferencia e revisao."""
    exam_access = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam_access.status != ExamStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente provas abertas podem ser encerradas.",
        )

    exam_access.status = ExamStatus.CLOSED
    db.add(
        AuditLog(
            exam_id=exam_access.id,
            actor_user_id=current_user.id,
            action="CLOSE_EXAM",
            target_label=exam_access.title,
            justification="Aplicação encerrada para conferência pós-prova.",
            previous_value={"status": ExamStatus.OPEN.value},
            new_value={"status": ExamStatus.CLOSED.value},
            affected_count=0,
        )
    )
    await db.commit()

    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    return await build_conference_data(db, exam)


@router.post("/exams/{exam_id}/reopen-application", response_model=ExamConferenceResponse)
async def reopen_exam_application(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamConferenceResponse:
    """Reabre a aplicacao em sala (CLOSED -> OPEN) caso necessario."""
    exam_access = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam_access.status != ExamStatus.CLOSED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente provas encerradas podem ser reabertas para aplicação.",
        )

    exam_access.status = ExamStatus.OPEN
    await db.commit()

    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    return await build_conference_data(db, exam)


@router.patch(
    "/exams/{exam_id}/students/{user_id}/absence",
    response_model=ExamConferenceResponse,
)
async def update_student_absence(
    exam_id: int,
    user_id: int,
    payload: StudentAbsencePayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> ExamConferenceResponse:
    """Marca ou desmarca um estudante como Ausente no OSCE."""
    exam_access = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    target = next((st for st in exam_access.enrolled_students if st.user_id == user_id), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Estudante não vinculado a este OSCE.",
        )

    prev_status = target.status
    target.status = payload.status
    if prev_status != payload.status:
        db.add(
            AuditLog(
                exam_id=exam_id,
                actor_user_id=current_user.id,
                action="UPDATE_STUDENT_ABSENCE",
                target_label=target.user.name,
                justification=(payload.justification or "Atualização de presença na conferência").strip(),
                previous_value={"status": prev_status.value},
                new_value={"status": payload.status.value},
                affected_count=1,
            )
        )
    await db.commit()

    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    return await build_conference_data(db, exam)


@router.post("/exams/{exam_id}/revisions/annul-item", response_model=RevisionActionResponse)
async def revise_annul_item(
    exam_id: int,
    payload: AnnulItemPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> RevisionActionResponse:
    """Anula (removendo do total ou pontuando para todos) ou restaura um item com recalculo."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    affected = await apply_annul_item(db, exam, current_user, payload)
    return RevisionActionResponse(
        message="Revisão de item aplicada com recálculo automático.",
        affected_evaluations=affected,
    )


@router.post("/exams/{exam_id}/revisions/update-item", response_model=RevisionActionResponse)
async def revise_item_scoring(
    exam_id: int,
    payload: UpdateItemScoringPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> RevisionActionResponse:
    """Altera pontuacoes/opcoes de um quesito ou teto do bloco e recalcula todas as notas."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    affected = await apply_update_item_scoring(db, exam, current_user, payload)
    return RevisionActionResponse(
        message="Pontuação atualizada e avaliações recalculadas sem apagar registros originais.",
        affected_evaluations=affected,
    )


@router.post(
    "/exams/{exam_id}/revisions/evaluations/{evaluation_id}",
    response_model=RevisionActionResponse,
)
async def revise_individual_evaluation(
    exam_id: int,
    evaluation_id: int,
    payload: AdjustEvaluationPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> RevisionActionResponse:
    """Corrige manualmente uma avaliacao individual preservando raw_answers e gravando auditoria."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    await apply_adjust_evaluation(db, exam, evaluation_id, current_user, payload)
    return RevisionActionResponse(
        message="Registro individual corrigido e registrado no histórico de auditoria.",
        affected_evaluations=1,
    )


@router.get(
    "/exams/{exam_id}/stations/{station_id}/impacted",
    response_model=list[ImpactedEvaluationItem],
)
async def list_impacted_evaluations(
    exam_id: int,
    station_id: int,
    only_with_notes: bool = Query(default=False),
    item_id: int | None = Query(default=None),
    option_id: str | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> list[ImpactedEvaluationItem]:
    """Lista apenas os estudantes impactados (com observacoes ou marcacao especifica) para revisao."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    evals = (
        await db.execute(
            select(Evaluation)
            .where(Evaluation.exam_id == exam_id, Evaluation.station_id == station_id)
            .options(selectinload(Evaluation.student))
        )
    ).scalars().all()

    filtered: list[ImpactedEvaluationItem] = []
    for ev in sorted(evals, key=lambda e: (e.student.name if e.student else "").lower()):
        if only_with_notes and not (ev.student_feedback or ev.internal_note):
            continue
        if item_id is not None:
            key = str(item_id)
            curr_val = (ev.current_answers or {}).get(key)
            if option_id is not None and curr_val != option_id:
                continue
            if option_id is None and key not in (ev.current_answers or {}):
                continue

        filtered.append(
            ImpactedEvaluationItem(
                evaluation_id=ev.id,
                student_id=ev.student_id,
                student_name=ev.student.name if ev.student else f"Estudante #{ev.student_id}",
                registration_number=ev.student.registration_number if ev.student else None,
                raw_score=ev.raw_score,
                final_score=ev.final_score,
                eliminated=ev.eliminated,
                raw_answers=dict(ev.raw_answers or {}),
                current_answers=dict(ev.current_answers or {}),
                student_feedback=ev.student_feedback,
                internal_note=ev.internal_note,
            )
        )

    return filtered


@router.get("/exams/{exam_id}/audit-logs", response_model=list[AuditLogPublic])
async def list_exam_audit_logs(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogPublic]:
    """Retorna o historico cronologico de auditoria de revisoes do OSCE."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    logs = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.exam_id == exam_id)
            .options(selectinload(AuditLog.actor))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        )
    ).scalars().all()

    return [
        AuditLogPublic(
            id=log.id,
            exam_id=log.exam_id,
            station_id=log.station_id,
            evaluation_id=log.evaluation_id,
            actor_user_id=log.actor_user_id,
            actor_name=log.actor.name if log.actor else "Usuário",
            actor_email=log.actor.email if log.actor else "",
            action=log.action,
            target_label=log.target_label,
            justification=log.justification,
            previous_value=dict(log.previous_value or {}),
            new_value=dict(log.new_value or {}),
            affected_count=log.affected_count,
            created_at=log.created_at,
        )
        for log in logs
    ]


@router.get("/exams/{exam_id}/export-excel")
async def export_exam_excel(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Exporta planilha Excel (.xlsx) consolidada + detalhamento por item + auditoria."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    exam = await load_exam_full_for_conference(db, exam_id)
    assert exam is not None
    conference = await build_conference_data(db, exam)
    logs = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.exam_id == exam_id)
            .options(selectinload(AuditLog.actor))
            .order_by(AuditLog.created_at.desc())
        )
    ).scalars().all()

    xlsx_bytes = build_conference_excel(exam, conference, list(logs))
    safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in exam.discipline)
    filename = f"notas_osce_{safe_slug}_{exam.id}.xlsx"

    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exams/{exam_id}/print-kit")
async def generate_print_kit(
    exam_id: int,
    sections: str = Query(
        default="all",
        description="Lista separada por virgula: doors,desks,examiners,actors,materials,attachments,checklists ou all",
    ),
    large_font: bool = Query(default=False, description="Modo acessibilidade com fonte ampliada"),
    output_format: str = Query(default="pdf", alias="format", pattern="^(pdf|html)$"),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Gera o Kit de Impressao do OSCE (PDF ou HTML) com suporte a acessibilidade."""
    exam_access = await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    stations = (
        await db.execute(
            select(Station)
            .where(Station.exam_id == exam_id)
            .options(
                selectinload(Station.attachments),
                selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items),
            )
            .order_by(Station.station_number.asc())
        )
    ).scalars().all()

    if sections.strip().lower() == "all":
        selected_sections = set(PRINT_SECTIONS_ALL)
    else:
        selected_sections = {
            s.strip().lower()
            for s in sections.split(",")
            if s.strip().lower() in PRINT_SECTIONS_ALL
        }
        if not selected_sections:
            selected_sections = set(PRINT_SECTIONS_ALL)

    if output_format == "html":
        html_str = render_print_kit_html(
            exam=exam_access,
            stations=list(stations),
            sections=selected_sections,
            large_font=large_font,
        )
        return HTMLResponse(content=html_str)

    pdf_bytes = build_print_kit_pdf(
        exam=exam_access,
        stations=list(stations),
        sections=selected_sections,
        large_font=large_font,
    )
    safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in exam_access.discipline)
    filename = f"kit_impressao_{safe_slug}_{exam_access.id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _notify_students_batch(
    recipients: list[tuple[str, str]],
    exam_title: str,
    discipline: str,
    academic_term: str,
) -> None:
    settings = get_settings()
    for email, name in recipients:
        try:
            await send_results_published_email(
                recipient_email=email,
                recipient_name=name,
                exam_title=exam_title,
                discipline=discipline,
                academic_term=academic_term,
                settings=settings,
            )
        except Exception:
            # Nao interrompe notificacoes restantes se um destinatario falhar
            continue


@router.post("/exams/{exam_id}/publish", response_model=PublishExamResponse)
async def publish_exam_results(
    exam_id: int,
    background_tasks: BackgroundTasks,
    notify_students: bool = Query(default=True),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> PublishExamResponse:
    """Libera oficialmente notas e espelhos aos estudantes e dispara e-mails de aviso."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status == ExamStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é possível liberar resultados de uma prova ainda em rascunho.",
        )
    if exam.status == ExamStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Os resultados deste OSCE já foram liberados.",
        )

    prev_status = exam.status.value
    exam.status = ExamStatus.PUBLISHED

    recipients = [
        (st.user.email, st.user.name)
        for st in exam.enrolled_students
        if st.user.is_active and st.user.email
    ]

    db.add(
        AuditLog(
            exam_id=exam.id,
            actor_user_id=current_user.id,
            action="PUBLISH_RESULTS",
            target_label=exam.title,
            justification="Liberação oficial dos resultados e feedbacks para os estudantes.",
            previous_value={"status": prev_status},
            new_value={"status": ExamStatus.PUBLISHED.value},
            affected_count=len(recipients),
        )
    )
    await db.commit()

    if notify_students and recipients:
        background_tasks.add_task(
            _notify_students_batch,
            recipients,
            exam.title,
            exam.discipline,
            exam.academic_term,
        )

    return PublishExamResponse(
        exam_id=exam.id,
        status=exam.status,
        notified_count=len(recipients) if notify_students else 0,
        message="Resultados liberados para os estudantes com sucesso.",
    )


@router.post("/exams/{exam_id}/unpublish", response_model=PublishExamResponse)
async def unpublish_exam_results(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> PublishExamResponse:
    """Oculta novamente os resultados (PUBLISHED -> CLOSED) caso necessario."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente provas publicadas podem ter os resultados ocultados.",
        )

    exam.status = ExamStatus.CLOSED
    db.add(
        AuditLog(
            exam_id=exam.id,
            actor_user_id=current_user.id,
            action="UNPUBLISH_RESULTS",
            target_label=exam.title,
            justification="Resultados temporariamente ocultados pela coordenação.",
            previous_value={"status": ExamStatus.PUBLISHED.value},
            new_value={"status": ExamStatus.CLOSED.value},
            affected_count=0,
        )
    )
    await db.commit()

    return PublishExamResponse(
        exam_id=exam.id,
        status=exam.status,
        notified_count=0,
        message="Resultados ocultados novamente.",
    )
