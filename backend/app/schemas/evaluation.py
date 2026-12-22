from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.exam import ExamShift, ExamStatus
from app.schemas.station import StationPublic


class EvaluatorStationBrief(BaseModel):
    id: int
    station_number: int
    title: str
    scenario: str | None = None
    clinical_case: str | None = None
    max_score: float = 0.0
    is_assigned_to_me: bool = False


class EvaluatorExamBrief(BaseModel):
    id: int
    title: str
    academic_term: str
    discipline: str
    shift: ExamShift
    station_duration_minutes: int
    floor_at_zero: bool
    status: ExamStatus
    assigned_station_number: int | None = None
    stations: list[EvaluatorStationBrief] = []


class BundleStudentItem(BaseModel):
    id: int
    name: str
    email: str
    registration_number: str | None = None


class BundleEvaluatedRecord(BaseModel):
    student_id: int
    evaluator_id: int
    evaluator_name: str
    final_score: float
    evaluated_at: datetime
    client_uuid: str


class StationOfflineBundle(BaseModel):
    exam: EvaluatorExamBrief
    station: StationPublic
    students: list[BundleStudentItem]
    already_evaluated: list[BundleEvaluatedRecord]


class EvaluationSyncItem(BaseModel):
    client_uuid: str = Field(..., min_length=8, max_length=64)
    exam_id: int
    station_id: int
    student_id: int
    answers: dict[str, str] = Field(default_factory=dict)
    student_feedback: str | None = None
    internal_note: str | None = None
    evaluated_at: datetime


class EvaluationSyncBatchPayload(BaseModel):
    items: list[EvaluationSyncItem] = Field(..., min_length=1, max_length=200)


class EvaluationSyncItemResult(BaseModel):
    client_uuid: str
    status: Literal["synced", "already_synced", "conflict", "error"]
    evaluation_id: int | None = None
    final_score: float | None = None
    eliminated: bool | None = None
    detail: str | None = None


class EvaluationSyncBatchResponse(BaseModel):
    results: list[EvaluationSyncItemResult]


class EvaluationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    station_id: int
    student_id: int
    evaluator_id: int
    client_uuid: str
    raw_score: float
    final_score: float
    eliminated: bool
    student_feedback: str | None = None
    evaluated_at: datetime
    synced_at: datetime
