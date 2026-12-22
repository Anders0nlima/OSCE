from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import secrets
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def generate_otp_code() -> str:
    """Gera um codigo numerico criptograficamente seguro de 6 digitos."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(code: str, settings: Settings | None = None) -> str:
    """Gera hash HMAC-SHA256 do codigo OTP usando a chave secreta da aplicacao."""
    cfg = settings or get_settings()
    return hmac.new(
        cfg.JWT_SECRET_KEY.encode("utf-8"),
        code.strip().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_otp_hash(code: str, code_hash: str, settings: Settings | None = None) -> bool:
    """Compara o codigo informado com o hash armazenado em tempo constante."""
    expected = hash_otp_code(code, settings)
    return hmac.compare_digest(expected, code_hash)


def _create_token(
    subject: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
    settings: Settings | None = None,
) -> str:
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, cfg.JWT_SECRET_KEY, algorithm=cfg.JWT_ALGORITHM)


def create_access_token(user_id: int, role: UserRole, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    return _create_token(
        subject=str(user_id),
        role=role.value,
        token_type="access",
        expires_delta=timedelta(minutes=cfg.ACCESS_TOKEN_EXPIRE_MINUTES),
        settings=cfg,
    )


def create_refresh_token(user_id: int, role: UserRole, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    return _create_token(
        subject=str(user_id),
        role=role.value,
        token_type="refresh",
        expires_delta=timedelta(days=cfg.REFRESH_TOKEN_EXPIRE_DAYS),
        settings=cfg,
    )


def decode_token(token: str, expected_type: str = "access", settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(token, cfg.JWT_SECRET_KEY, algorithms=[cfg.JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido ou expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tipo de token invalido.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve e valida o usuario autenticado a partir do Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticacao necessaria.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(credentials.credentials, expected_type="access")
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token malformado.",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario nao encontrado ou inativo.",
        )
    return user


def require_roles(*allowed_roles: UserRole):
    """Dependencia de autorizacao por perfil (RBAC)."""

    async def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Voce nao tem permissao para acessar este recurso.",
            )
        return current_user

    return _role_guard
