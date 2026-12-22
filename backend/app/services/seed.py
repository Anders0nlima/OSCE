from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.user import User, UserRole


async def seed_initial_admin(db: AsyncSession, settings: Settings | None = None) -> User | None:
    """Cria o primeiro perfil Administrador se ainda nao existir na base."""
    cfg = settings or get_settings()
    admin_email = cfg.ADMIN_SEED_EMAIL.strip().lower()
    if not admin_email:
        return None

    result = await db.execute(select(User).where(User.email == admin_email))
    existing = result.scalar_one_or_none()
    if existing is not None:
        return existing

    admin = User(
        name=cfg.ADMIN_SEED_NAME.strip() or "Administrador FAMED",
        email=admin_email,
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add(admin)
    await db.commit()
    await db.refresh(admin)
    return admin
