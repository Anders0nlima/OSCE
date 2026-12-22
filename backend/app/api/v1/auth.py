from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.email import send_otp_email
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_otp_code,
    get_current_user,
    hash_otp_code,
    verify_otp_hash,
)
from app.models.auth_code import AuthCode
from app.models.user import User
from app.schemas.auth import (
    RefreshTokenPayload,
    RequestCodePayload,
    RequestCodeResponse,
    TokenResponse,
    VerifyCodePayload,
)
from app.schemas.user import UserPublic

router = APIRouter(prefix="/auth", tags=["Autenticacao"])


def _ensure_utc(dt: datetime) -> datetime:
    """Garante comparacao segura entre datetimes naive (SQLite) e aware (PostgreSQL)."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


@router.post("/request-code", response_model=RequestCodeResponse)
async def request_otp_code(
    payload: RequestCodePayload,
    db: AsyncSession = Depends(get_db),
) -> RequestCodeResponse:
    """Gera e envia um codigo OTP de 6 digitos para um e-mail autorizado."""
    settings = get_settings()
    normalized_email = payload.email.strip().lower()

    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="E-mail não autorizado ou inativo. Procure a coordenação ou administração da FAMED.",
        )

    now = datetime.now(UTC)

    # Evita spam de envios repetidos dentro da janela de cooldown
    latest_result = await db.execute(
        select(AuthCode)
        .where(AuthCode.user_id == user.id, AuthCode.used_at.is_(None))
        .order_by(AuthCode.created_at.desc())
        .limit(1)
    )
    latest_code = latest_result.scalar_one_or_none()
    if latest_code is not None:
        elapsed = (now - _ensure_utc(latest_code.created_at)).total_seconds()
        if elapsed < settings.OTP_RESEND_COOLDOWN_SECONDS:
            wait_seconds = int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Aguarde {wait_seconds}s antes de solicitar um novo código.",
            )

    # Invalida codigos pendentes anteriores desse usuario
    await db.execute(
        update(AuthCode)
        .where(AuthCode.user_id == user.id, AuthCode.used_at.is_(None))
        .values(used_at=now)
    )

    otp_code = generate_otp_code()
    auth_code = AuthCode(
        user_id=user.id,
        code_hash=hash_otp_code(otp_code, settings),
        expires_at=now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
    )
    db.add(auth_code)
    await db.commit()

    await send_otp_email(
        recipient_email=user.email,
        recipient_name=user.name,
        otp_code=otp_code,
        settings=settings,
    )

    return RequestCodeResponse(
        message="Código de acesso enviado para o seu e-mail institucional.",
        expires_in_minutes=settings.OTP_EXPIRE_MINUTES,
    )


@router.post("/verify-code", response_model=TokenResponse)
async def verify_otp_code(
    payload: VerifyCodePayload,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Valida o codigo de 6 digitos e emite os tokens JWT de acesso e renovacao."""
    settings = get_settings()
    normalized_email = payload.email.strip().lower()

    user_result = await db.execute(select(User).where(User.email == normalized_email))
    user = user_result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas ou usuário inativo.",
        )

    code_result = await db.execute(
        select(AuthCode)
        .where(AuthCode.user_id == user.id, AuthCode.used_at.is_(None))
        .order_by(AuthCode.created_at.desc())
        .limit(1)
    )
    auth_code = code_result.scalar_one_or_none()
    if auth_code is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nenhum código ativo encontrado. Solicite um novo código.",
        )

    now = datetime.now(UTC)
    if _ensure_utc(auth_code.expires_at) < now:
        auth_code.used_at = now
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Código expirado. Solicite um novo código.",
        )

    if auth_code.attempts >= settings.OTP_MAX_ATTEMPTS:
        auth_code.used_at = now
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Limite de tentativas excedido. Solicite um novo código.",
        )

    if not verify_otp_hash(payload.code, auth_code.code_hash, settings):
        auth_code.attempts += 1
        remaining = max(0, settings.OTP_MAX_ATTEMPTS - auth_code.attempts)
        if remaining == 0:
            auth_code.used_at = now
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Código incorreto. Tentativas restantes: {remaining}.",
        )

    auth_code.used_at = now
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(user.id, user.role, settings),
        refresh_token=create_refresh_token(user.id, user.role, settings),
        user=UserPublic.model_validate(user),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_session(
    payload: RefreshTokenPayload,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Renova o access token usando um refresh token valido."""
    settings = get_settings()
    decoded = decode_token(payload.refresh_token, expected_type="refresh", settings=settings)

    try:
        user_id = int(decoded["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token malformado.",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário não encontrado ou inativo.",
        )

    return TokenResponse(
        access_token=create_access_token(user.id, user.role, settings),
        refresh_token=create_refresh_token(user.id, user.role, settings),
        user=UserPublic.model_validate(user),
    )


@router.get("/me", response_model=UserPublic)
async def read_current_user(current_user: User = Depends(get_current_user)) -> UserPublic:
    """Retorna os dados do usuario autenticado."""
    return UserPublic.model_validate(current_user)
