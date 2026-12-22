from pathlib import Path
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.exams import _load_exam_for_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import require_roles
from app.models.exam import ExamStatus
from app.models.station import (
    ChecklistBlock,
    ChecklistItem,
    Station,
    StationAttachment,
)
from app.models.user import User, UserRole
from app.schemas.station import (
    ChecklistBlockPublic,
    ChecklistItemPublic,
    ChecklistPutPayload,
    StationAttachmentPublic,
    StationCreatePayload,
    StationPublic,
    StationUpdatePayload,
)
from app.services.scoring import calculate_block_max_score, calculate_station_max_score

router = APIRouter(tags=["Estacoes e Checklists"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def _safe_filename(original: str) -> str:
    base = Path(original or "anexo").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:160] or "anexo"


def _station_to_public(station: Station) -> StationPublic:
    blocks_public: list[ChecklistBlockPublic] = []
    for blk in sorted(station.checklist_blocks, key=lambda b: b.order_index):
        blk_max = calculate_block_max_score(blk.items)
        if blk.max_score is not None:
            blk_max = min(blk_max, float(blk.max_score))
        blocks_public.append(
            ChecklistBlockPublic(
                id=blk.id,
                station_id=blk.station_id,
                order_index=blk.order_index,
                title=blk.title,
                max_score=blk.max_score,
                computed_max_score=round(blk_max, 4),
                items=[
                    ChecklistItemPublic.model_validate(i)
                    for i in sorted(blk.items, key=lambda i: i.order_index)
                ],
            )
        )

    return StationPublic(
        id=station.id,
        exam_id=station.exam_id,
        station_number=station.station_number,
        title=station.title,
        major_area=station.major_area,
        system_name=station.system_name,
        competency=station.competency,
        scenario=station.scenario,
        clinical_case=station.clinical_case,
        use_door_command=station.use_door_command,
        door_command=station.door_command,
        use_desk_command=station.use_desk_command,
        desk_command=station.desk_command,
        use_examiner_notes=station.use_examiner_notes,
        examiner_notes=station.examiner_notes,
        use_actor_script=station.use_actor_script,
        actor_script=station.actor_script,
        use_materials=station.use_materials,
        materials_list=station.materials_list,
        weight=station.weight,
        max_score=calculate_station_max_score(station.checklist_blocks),
        created_at=station.created_at,
        updated_at=station.updated_at,
        attachments=[StationAttachmentPublic.model_validate(a) for a in station.attachments],
        checklist_blocks=blocks_public,
    )


async def _load_station_with_access(
    station_id: int,
    current_user: User,
    db: AsyncSession,
    require_edit: bool = False,
) -> Station:
    exam_id = (
        await db.execute(select(Station.exam_id).where(Station.id == station_id))
    ).scalar_one_or_none()
    if exam_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estação não encontrada."
        )

    await _load_exam_for_user(exam_id, current_user, db, require_edit=require_edit)

    stmt = (
        select(Station)
        .where(Station.id == station_id)
        .options(
            selectinload(Station.attachments),
            selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items),
        )
        .execution_options(populate_existing=True)
    )
    station = (await db.execute(stmt)).scalar_one_or_none()
    if station is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estação não encontrada."
        )
    return station


@router.get("/exams/{exam_id}/stations", response_model=list[StationPublic])
async def list_exam_stations(
    exam_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> list[StationPublic]:
    """Lista todas as estacoes de um OSCE com seus blocos, itens e anexos."""
    await _load_exam_for_user(exam_id, current_user, db, require_edit=False)
    stmt = (
        select(Station)
        .where(Station.exam_id == exam_id)
        .options(
            selectinload(Station.attachments),
            selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items),
        )
        .order_by(Station.station_number.asc())
    )
    stations = (await db.execute(stmt)).scalars().all()
    return [_station_to_public(st) for st in stations]


@router.post(
    "/exams/{exam_id}/stations",
    response_model=StationPublic,
    status_code=status.HTTP_201_CREATED,
)
async def create_station(
    exam_id: int,
    payload: StationCreatePayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationPublic:
    """Cria uma nova estacao dentro do OSCE."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)

    existing_numbers = {
        s.station_number
        for s in (
            await db.execute(select(Station).where(Station.exam_id == exam.id))
        )
        .scalars()
        .all()
    }
    if payload.station_number is None:
        number = 1
        while number in existing_numbers:
            number += 1
    else:
        number = payload.station_number
        if number in existing_numbers:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Já existe uma Estação {number} neste OSCE.",
            )

    station = Station(
        exam_id=exam.id,
        station_number=number,
        title=payload.title.strip(),
        major_area=payload.major_area.strip() if payload.major_area else None,
        system_name=payload.system_name.strip() if payload.system_name else None,
        competency=payload.competency.strip() if payload.competency else None,
        scenario=payload.scenario.strip() if payload.scenario else None,
        clinical_case=payload.clinical_case.strip() if payload.clinical_case else None,
        use_door_command=payload.use_door_command,
        door_command=payload.door_command,
        use_desk_command=payload.use_desk_command,
        desk_command=payload.desk_command,
        use_examiner_notes=payload.use_examiner_notes,
        examiner_notes=payload.examiner_notes,
        use_actor_script=payload.use_actor_script,
        actor_script=payload.actor_script,
        use_materials=payload.use_materials,
        materials_list=payload.materials_list,
        weight=payload.weight,
    )
    db.add(station)
    await db.commit()

    loaded = await _load_station_with_access(station.id, current_user, db)
    return _station_to_public(loaded)


@router.get("/stations/{station_id}", response_model=StationPublic)
async def get_station(
    station_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationPublic:
    station = await _load_station_with_access(station_id, current_user, db, require_edit=False)
    return _station_to_public(station)


@router.patch("/stations/{station_id}", response_model=StationPublic)
async def update_station(
    station_id: int,
    payload: StationUpdatePayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationPublic:
    """Atualiza metadados e blocos de texto da estacao."""
    station = await _load_station_with_access(station_id, current_user, db, require_edit=True)
    update_data = payload.model_dump(exclude_unset=True)

    if "station_number" in update_data and update_data["station_number"] != station.station_number:
        conflict = (
            await db.execute(
                select(Station).where(
                    Station.exam_id == station.exam_id,
                    Station.station_number == update_data["station_number"],
                    Station.id != station.id,
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Já existe uma Estação {update_data['station_number']} neste OSCE.",
            )

    for field, value in update_data.items():
        if isinstance(value, str) and field in {
            "title",
            "major_area",
            "system_name",
            "competency",
            "scenario",
            "clinical_case",
        }:
            value = value.strip() or None
        setattr(station, field, value)

    await db.commit()
    reloaded = await _load_station_with_access(station.id, current_user, db)
    return _station_to_public(reloaded)


@router.delete("/stations/{station_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_station(
    station_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> None:
    station = await _load_station_with_access(station_id, current_user, db, require_edit=True)
    exam = await _load_exam_for_user(station.exam_id, current_user, db, require_edit=True)
    if exam.status != ExamStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Somente estações de avaliações em rascunho podem ser excluídas.",
        )

    for att in station.attachments:
        path = Path(att.storage_path)
        if path.exists():
            path.unlink(missing_ok=True)

    await db.delete(station)
    await db.commit()


@router.put("/stations/{station_id}/checklist", response_model=StationPublic)
async def save_station_checklist(
    station_id: int,
    payload: ChecklistPutPayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationPublic:
    """Salva toda a estrutura de blocos e itens do checklist da estacao."""
    station = await _load_station_with_access(station_id, current_user, db, require_edit=True)

    for existing_block in list(station.checklist_blocks):
        await db.delete(existing_block)
    await db.flush()

    for blk_idx, blk_in in enumerate(payload.blocks):
        block = ChecklistBlock(
            station_id=station.id,
            order_index=blk_idx,
            title=blk_in.title.strip(),
            max_score=blk_in.max_score,
        )
        db.add(block)
        await db.flush()

        for item_idx, item_in in enumerate(blk_in.items):
            item = ChecklistItem(
                block_id=block.id,
                order_index=item_idx,
                prompt=item_in.prompt.strip(),
                description=item_in.description.strip() if item_in.description else None,
                item_type=item_in.item_type,
                options=[opt.model_dump() for opt in item_in.options],
                evaluated_by_actor=item_in.evaluated_by_actor,
                eliminatory_option_id=item_in.eliminatory_option_id,
            )
            db.add(item)

    await db.commit()
    reloaded = await _load_station_with_access(station.id, current_user, db)
    return _station_to_public(reloaded)


@router.post(
    "/stations/{station_id}/attachments",
    response_model=StationAttachmentPublic,
    status_code=status.HTTP_201_CREATED,
)
async def upload_station_attachment(
    station_id: int,
    file: UploadFile = File(...),
    label: str | None = Form(default=None),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationAttachmentPublic:
    """Anexa PDF ou imagem medica (ECG, RX, CTG, foto clinica) a uma estacao."""
    settings = get_settings()
    station = await _load_station_with_access(station_id, current_user, db, require_edit=True)

    safe_name = _safe_filename(file.filename or "anexo")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato de anexo inválido. Envie PDF, PNG, JPG ou WEBP.",
        )

    content = await file.read()
    max_bytes = settings.MAX_ATTACHMENT_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo excede o limite de {settings.MAX_ATTACHMENT_SIZE_MB} MB.",
        )

    target_dir = Path(settings.UPLOAD_DIR) / "stations" / str(station.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    disk_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    target_path = target_dir / disk_name
    target_path.write_bytes(content)

    attachment = StationAttachment(
        station_id=station.id,
        label=label.strip() if label and label.strip() else safe_name,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        file_size=len(content),
        storage_path=str(target_path),
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    return StationAttachmentPublic.model_validate(attachment)


@router.get("/stations/{station_id}/attachments/{attachment_id}/file")
async def download_station_attachment(
    station_id: int,
    attachment_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Serve um anexo protegido da estacao para docentes autorizados."""
    station = await _load_station_with_access(station_id, current_user, db, require_edit=False)
    att = next((a for a in station.attachments if a.id == attachment_id), None)
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anexo não encontrado.")

    path = Path(att.storage_path)
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Arquivo físico não encontrado."
        )

    return FileResponse(path=path, media_type=att.content_type, filename=att.filename)


@router.delete(
    "/stations/{station_id}/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_station_attachment(
    station_id: int,
    attachment_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> None:
    station = await _load_station_with_access(station_id, current_user, db, require_edit=True)
    att = next((a for a in station.attachments if a.id == attachment_id), None)
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anexo não encontrado.")

    Path(att.storage_path).unlink(missing_ok=True)
    await db.delete(att)
    await db.commit()
