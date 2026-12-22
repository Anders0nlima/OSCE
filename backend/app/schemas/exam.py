from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field

from app.models.exam import (
    ExamShift,
    ExamStatus,
    GradingRule,
    StaffRole,
    StudentExamStatus,
)
from app.schemas.user import UserPublic


class ExamCreatePayload(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    academic_term: str = Field(..., min_length=2, max_length=32)
    discipline: str = Field(..., min_length=1, max_length=160)
    semester: str | None = Field(default=None, max_length=64)
    exam_date: date | None = None
    shift: ExamShift = ExamShift.UNICO
    station_duration_minutes: int = Field(default=10, ge=1, le=120)
    grading_rule: GradingRule = GradingRule.SIMPLE_AVERAGE
    target_scale: float = Field(default=10.0, gt=0, le=1000)
    floor_at_zero: bool = True


class ExamUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    academic_term: str | None = Field(default=None, min_length=2, max_length=32)
    discipline: str | None = Field(default=None, min_length=1, max_length=160)
    semester: str | None = Field(default=None, max_length=64)
    exam_date: date | None = None
    shift: ExamShift | None = None
    station_duration_minutes: int | None = Field(default=None, ge=1, le=120)
    grading_rule: GradingRule | None = None
    target_scale: float | None = Field(default=None, gt=0, le=1000)
    floor_at_zero: bool | None = None


class ExamStaffPayload(BaseModel):
    user_id: int
    staff_role: StaffRole = StaffRole.EVALUATOR
    assigned_station_number: int | None = Field(default=None, ge=1, le=50)


class ExamStaffPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    user_id: int
    staff_role: StaffRole
    assigned_station_number: int | None = None
    created_at: datetime
    user: UserPublic


class ExamStudentsEnrollPayload(BaseModel):
    user_ids: list[int] = Field(..., min_length=1)


class ExamStudentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    user_id: int
    status: StudentExamStatus
    created_at: datetime
    user: UserPublic


class ExamSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    academic_term: str
    discipline: str
    semester: str | None = None
    exam_date: date | None = None
    shift: ExamShift
    station_duration_minutes: int
    grading_rule: GradingRule
    target_scale: float
    floor_at_zero: bool
    status: ExamStatus
    created_by_id: int
    created_at: datetime
    updated_at: datetime
    staff_count: int = 0
    students_count: int = 0
    stations_count: int = 0


class ExamDetail(ExamSummary):
    staff_members: list[ExamStaffPublic] = []
    enrolled_students: list[ExamStudentPublic] = []
