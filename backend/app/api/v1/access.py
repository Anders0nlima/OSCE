from fastapi import APIRouter, Depends

from app.core.security import require_roles
from app.models.user import User, UserRole

router = APIRouter(prefix="/access", tags=["Controle de Acesso"])


@router.get("/admin-check")
async def admin_check(current_user: User = Depends(require_roles(UserRole.ADMIN))) -> dict[str, str]:
    """Rota protegida exclusiva para Administradores."""
    return {"status": "authorized", "role": current_user.role.value, "user": current_user.email}


@router.get("/professor-check")
async def professor_check(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROFESSOR)),
) -> dict[str, str]:
    """Rota protegida para Professores e Administradores."""
    return {"status": "authorized", "role": current_user.role.value, "user": current_user.email}


@router.get("/student-check")
async def student_check(
    current_user: User = Depends(require_roles(UserRole.STUDENT, UserRole.ADMIN)),
) -> dict[str, str]:
    """Rota protegida para Estudantes (e Admin para verificacao)."""
    return {"status": "authorized", "role": current_user.role.value, "user": current_user.email}
