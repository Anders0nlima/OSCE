from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import UserPublic


class RequestCodePayload(BaseModel):
    email: EmailStr


class RequestCodeResponse(BaseModel):
    message: str
    expires_in_minutes: int


class VerifyCodePayload(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class RefreshTokenPayload(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserPublic
