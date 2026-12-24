from pathlib import Path
import shutil
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.exams import _load_exam_for_user
from app.api.v1.stations import _load_station_with_access, _station_to_public
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import require_roles
from app.models.station import (
    ChecklistBlock,
    ChecklistItem,
    Station,
    StationAttachment,
)
from app.models.user import User, UserRole
from app.schemas.institutional import StationBankItem, StationBankResponse
from app.schemas.station import StationPublic
from app.services.scoring import calculate_station_max_score
from app.services.station_import import build_station_template_xlsx, parse_station_excel

router = APIRouter(tags=["Banco de Estacoes"])


@router.get("/station-bank", response_model=StationBankResponse)
async def list_station_bank(
    search: str | None = Query(default=None),
    major_area: str | None = Query(default=None),
    system_name: str | None = Query(default=None),
    scenario: str | None = Query(default=None),
    discipline: str | None = Query(default=None),
    _current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationBankResponse:
    """Lista todas as estacoes historicas para reutilizacao e clonagem entre semestres."""
    stmt = (
        select(Station)
        .options(
            selectinload(Station.exam),
            selectinload(Station.attachments),
            selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items),
        )
        .order_by(Station.created_at.desc())
    )
    all_stations = (await db.execute(stmt)).scalars().all()

    major_areas = sorted({s.major_area for s in all_stations if s.major_area})
    systems = sorted({s.system_name for s in all_stations if s.system_name})
    scenarios = sorted({s.scenario for s in all_stations if s.scenario})
    disciplines = sorted({s.exam.discipline for s in all_stations if s.exam and s.exam.discipline})

    filtered: list[StationBankItem] = []
    q = (search or "").strip().lower()

    for st in all_stations:
        if major_area and (st.major_area or "") != major_area:
            continue
        if system_name and (st.system_name or "") != system_name:
            continue
        if scenario and (st.scenario or "") != scenario:
            continue
        if discipline and (st.exam.discipline if st.exam else "") != discipline:
            continue
        if q:
            haystack = " ".join(
                [
                    st.title or "",
                    st.clinical_case or "",
                    st.major_area or "",
                    st.system_name or "",
                    st.competency or "",
                    st.exam.discipline if st.exam else "",
                ]
            ).lower()
            if q not in haystack:
                continue

        items_count = sum(len(b.items) for b in st.checklist_blocks)
        filtered.append(
            StationBankItem(
                station_id=st.id,
                exam_id=st.exam_id,
                exam_title=st.exam.title if st.exam else "",
                academic_term=st.exam.academic_term if st.exam else "",
                discipline=st.exam.discipline if st.exam else "",
                station_number=st.station_number,
                title=st.title,
                major_area=st.major_area,
                system_name=st.system_name,
                competency=st.competency,
                scenario=st.scenario,
                clinical_case=st.clinical_case,
                max_score=calculate_station_max_score(st.checklist_blocks),
                blocks_count=len(st.checklist_blocks),
                items_count=items_count,
                attachments_count=len(st.attachments),
                created_at=st.created_at,
            )
        )

    return StationBankResponse(
        items=filtered,
        major_areas=major_areas,
        systems=systems,
        scenarios=scenarios,
        disciplines=disciplines,
    )


@router.post(
    "/exams/{exam_id}/stations/clone-from/{source_station_id}",
    response_model=StationPublic,
    status_code=status.HTTP_201_CREATED,
)
async def clone_station_into_exam(
    exam_id: int,
    source_station_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationPublic:
    """Clona uma estacao do Banco de Estacoes (com checklist e anexos) para um OSCE."""
    settings = get_settings()
    target_exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)

    source = (
        await db.execute(
            select(Station)
            .where(Station.id == source_station_id)
            .options(
                selectinload(Station.attachments),
                selectinload(Station.checklist_blocks).selectinload(ChecklistBlock.items),
            )
        )
    ).scalar_one_or_none()
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estação de origem não encontrada."
        )

    existing_numbers = {s.station_number for s in target_exam.stations}
    next_number = 1
    while next_number in existing_numbers:
        next_number += 1

    cloned = Station(
        exam_id=target_exam.id,
        station_number=next_number,
        title=source.title,
        major_area=source.major_area,
        system_name=source.system_name,
        competency=source.competency,
        scenario=source.scenario,
        clinical_case=source.clinical_case,
        use_door_command=source.use_door_command,
        door_command=source.door_command,
        use_desk_command=source.use_desk_command,
        desk_command=source.desk_command,
        use_examiner_notes=source.use_examiner_notes,
        examiner_notes=source.examiner_notes,
        use_actor_script=source.use_actor_script,
        actor_script=source.actor_script,
        use_materials=source.use_materials,
        materials_list=source.materials_list,
        weight=source.weight,
    )
    db.add(cloned)
    await db.flush()

    for blk in sorted(source.checklist_blocks, key=lambda b: b.order_index):
        new_blk = ChecklistBlock(
            station_id=cloned.id,
            order_index=blk.order_index,
            title=blk.title,
            max_score=blk.max_score,
        )
        db.add(new_blk)
        await db.flush()
        for item in sorted(blk.items, key=lambda i: i.order_index):
            db.add(
                ChecklistItem(
                    block_id=new_blk.id,
                    order_index=item.order_index,
                    prompt=item.prompt,
                    description=item.description,
                    item_type=item.item_type,
                    options=[dict(o) for o in (item.options or [])],
                    evaluated_by_actor=item.evaluated_by_actor,
                    eliminatory_option_id=item.eliminatory_option_id,
                    is_annulled=False,
                )
            )

    for att in source.attachments:
        src_path = Path(att.storage_path)
        if src_path.exists():
            dest_dir = Path(settings.UPLOAD_DIR) / "stations" / str(cloned.id)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_path = dest_dir / f"{uuid.uuid4().hex[:12]}_{att.filename}"
            shutil.copy2(src_path, dest_path)
            db.add(
                StationAttachment(
                    station_id=cloned.id,
                    label=att.label,
                    filename=att.filename,
                    content_type=att.content_type,
                    file_size=att.file_size,
                    storage_path=str(dest_path),
                )
            )

    await db.commit()
    loaded = await _load_station_with_access(cloned.id, current_user, db)
    return _station_to_public(loaded)


@router.get("/station-bank/import-template")
async def download_station_import_template(
    _current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
) -> Response:
    """Baixa planilha Excel modelo para importacao de estacao e checklist."""
    content = build_station_template_xlsx()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="modelo_estacao_osce.xlsx"'},
    )


@router.post(
    "/exams/{exam_id}/stations/import-excel",
    response_model=StationPublic,
    status_code=status.HTTP_201_CREATED,
)
async def import_station_from_excel(
    exam_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> StationPublic:
    """Importa uma estacao completa + checklist a partir de planilha Excel padronizada."""
    exam = await _load_exam_for_user(exam_id, current_user, db, require_edit=True)
    if not (file.filename or "").lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envie um arquivo Excel (.xlsx) no padrão do modelo de estação.",
        )

    existing_numbers = {s.station_number for s in exam.stations}
    next_number = 1
    while next_number in existing_numbers:
        next_number += 1

    content = await file.read()
    station = parse_station_excel(content, exam.id, next_number)
    db.add(station)
    await db.commit()

    loaded = await _load_station_with_access(station.id, current_user, db)
    return _station_to_public(loaded)
