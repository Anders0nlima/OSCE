from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User, UserRole
from app.schemas.user import (
    UserCreatePayload,
    UserImportResult,
    UserListResponse,
    UserPublic,
    UserUpdatePayload,
)
from app.services.user_import import build_import_template_xlsx, process_user_import

router = APIRouter(prefix="/users", tags=["Usuarios"])


@router.get("", response_model=UserListResponse)
async def list_users(
    search: str | None = Query(default=None, description="Busca por nome, e-mail ou matricula"),
    role: UserRole | None = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
    db: AsyncSession = Depends(get_db),
) -> UserListResponse:
    """Lista usuarios com busca textual e filtro por perfil."""
    filters = []
    if role is not None:
        filters.append(User.role == role)
    if active_only:
        filters.append(User.is_active.is_(True))
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                User.name.ilike(term),
                User.email.ilike(term),
                User.registration_number.ilike(term),
            )
        )

    count_stmt = select(func.count(User.id))
    list_stmt = select(User).order_by(User.name.asc()).offset(offset).limit(limit)
    for f in filters:
        count_stmt = count_stmt.where(f)
        list_stmt = list_stmt.where(f)

    total = int((await db.execute(count_stmt)).scalar_one())
    users = (await db.execute(list_stmt)).scalars().all()
    return UserListResponse(
        items=[UserPublic.model_validate(u) for u in users],
        total=total,
    )


@router.post("", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreatePayload,
    _current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserPublic:
    """Cadastra manualmente um usuario autorizado."""
    normalized_email = payload.email.strip().lower()
    normalized_reg = payload.registration_number.strip() if payload.registration_number else None
    if normalized_reg == "":
        normalized_reg = None

    dup_email = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if dup_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um usuário cadastrado com este e-mail.",
        )

    if normalized_reg:
        dup_reg = (
            await db.execute(select(User).where(User.registration_number == normalized_reg))
        ).scalar_one_or_none()
        if dup_reg is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Já existe um usuário cadastrado com esta matrícula.",
            )

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        registration_number=normalized_reg,
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserPublic.model_validate(user)


@router.patch("/{user_id}", response_model=UserPublic)
async def update_user(
    user_id: int,
    payload: UserUpdatePayload,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserPublic:
    """Atualiza dados, perfil ou status de ativacao de um usuario."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")

    if user.id == current_user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode desativar sua própria conta administrativa.",
        )

    if payload.name is not None:
        user.name = payload.name.strip()

    if payload.registration_number is not None:
        normalized_reg = payload.registration_number.strip() or None
        if normalized_reg and normalized_reg != user.registration_number:
            dup_reg = (
                await db.execute(
                    select(User).where(
                        User.registration_number == normalized_reg, User.id != user.id
                    )
                )
            ).scalar_one_or_none()
            if dup_reg is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Matrícula já vinculada a outro usuário.",
                )
        user.registration_number = normalized_reg

    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active

    await db.commit()
    await db.refresh(user)
    return UserPublic.model_validate(user)


@router.post("/import", response_model=UserImportResult)
async def import_users_batch(
    file: UploadFile = File(...),
    default_role: UserRole = Query(default=UserRole.STUDENT),
    dry_run: bool = Query(default=False),
    _current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserImportResult:
    """Importa usuarios em lote (Excel/CSV) com validacao e upsert sem duplicidade."""
    content = await file.read()
    result, _ = await process_user_import(
        db=db,
        file_bytes=content,
        filename=file.filename or "",
        default_role=default_role,
        allow_role_override=True,
        dry_run=dry_run,
    )
    return result


@router.get("/import-template")
async def download_import_template(
    _current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
) -> Response:
    """Baixa uma planilha Excel modelo para importacao de usuarios e turmas."""
    content = build_import_template_xlsx()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="modelo_importacao_osce.xlsx"'},
    )
