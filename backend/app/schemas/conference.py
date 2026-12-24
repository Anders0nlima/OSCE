from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.exam import ExamShift, ExamStatus, GradingRule, StudentExamStatus
from app.schemas.station import ChecklistOptionSchema


class ConferenceStationInfo(BaseModel):
    id: int
    station_number: int
    title: str
    max_score: float
    weight: float
    evaluated_count: int


class ConferenceCell(BaseModel):
    station_id: int
    evaluation_id: int | None = None
    cell_status: Literal["EVALUATED", "PENDING", "ABSENT"]
    raw_score: float | None = None
    final_score: float | None = None
    eliminated: bool = False
    evaluator_name: str | None = None
    evaluated_at: datetime | None = None
    raw_answers: dict[str, str] = Field(default_factory=dict)
    current_answers: dict[str, str] = Field(default_factory=dict)
    student_feedback: str | None = None
    internal_note: str | None = None


class ConferenceStudentRow(BaseModel):
    student_id: int
    name: str
    email: str
    registration_number: str | None = None
    student_status: StudentExamStatus
    cells: list[ConferenceCell]
    total_score: float
    final_grade: float


class ConferenceSummary(BaseModel):
    total_students: int
    absent_students: int
    total_cells: int
    evaluated_cells: int
    pending_cells: int
    average_final_grade: float


class ExamConferenceResponse(BaseModel):
    exam_id: int
    title: str
    academic_term: str
    discipline: str
    shift: ExamShift
    status: ExamStatus
    grading_rule: GradingRule
    target_scale: float
    floor_at_zero: bool
    stations: list[ConferenceStationInfo]
    rows: list[ConferenceStudentRow]
    summary: ConferenceSummary


class StudentAbsencePayload(BaseModel):
    status: StudentExamStatus
    justification: str | None = Field(default=None, max_length=500)


class AnnulItemPayload(BaseModel):
    station_id: int
    item_id: int
    mode: Literal["REMOVE_FROM_TOTAL", "GRANT_FULL_POINTS", "RESTORE"]
    justification: str = Field(..., min_length=3, max_length=1000)


class UpdateItemScoringPayload(BaseModel):
    station_id: int
    item_id: int
    options: list[ChecklistOptionSchema] = Field(..., min_length=2)
    eliminatory_option_id: str | None = None
    block_max_score: float | None = Field(default=None, ge=0)
    update_block_max_score: bool = False
    justification: str = Field(..., min_length=3, max_length=1000)


class AdjustEvaluationPayload(BaseModel):
    current_answers: dict[str, str]
    student_feedback: str | None = None
    internal_note: str | None = None
    justification: str = Field(..., min_length=3, max_length=1000)


class RevisionActionResponse(BaseModel):
    message: str
    affected_evaluations: int


class ImpactedEvaluationItem(BaseModel):
    evaluation_id: int
    student_id: int
    student_name: str
    registration_number: str | None = None
    raw_score: float
    final_score: float
    eliminated: bool
    raw_answers: dict[str, str]
    current_answers: dict[str, str]
    student_feedback: str | None = None
    internal_note: str | None = None


class AuditLogPublic(BaseModel):
    id: int
    exam_id: int
    station_id: int | None = None
    evaluation_id: int | None = None
    actor_user_id: int
    actor_name: str
    actor_email: str
    action: str
    target_label: str
    justification: str
    previous_value: dict
    new_value: dict
    affected_count: int
    created_at: datetime
