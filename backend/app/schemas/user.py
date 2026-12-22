from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.user import UserRole


class UserPublic(BaseModel):
    """Representacao publica do usuario autenticado."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    registration_number: str | None = None
    role: UserRole
    is_active: bool
    created_at: datetime
