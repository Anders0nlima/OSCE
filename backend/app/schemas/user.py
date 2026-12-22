from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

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


class UserCreatePayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    email: EmailStr
    registration_number: str | None = Field(default=None, max_length=64)
    role: UserRole = UserRole.STUDENT
    is_active: bool = True


class UserUpdatePayload(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    registration_number: str | None = Field(default=None, max_length=64)
    role: UserRole | None = None
    is_active: bool | None = None


class UserListResponse(BaseModel):
    items: list[UserPublic]
    total: int


class ImportIssue(BaseModel):
    row_number: int
    name: str = ""
    email: str = ""
    registration_number: str = ""
    severity: Literal["error", "warning"]
    message: str


class UserImportResult(BaseModel):
    dry_run: bool
    total_rows: int
    valid_rows: int
    created_count: int
    reused_count: int
    updated_count: int
    enrolled_count: int = 0
    error_count: int
    warning_count: int
    issues: list[ImportIssue]
    users: list[UserPublic]
