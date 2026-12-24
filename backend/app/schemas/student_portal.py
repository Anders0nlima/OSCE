from datetime import date, datetime
from pydantic import BaseModel

from app.models.exam import ExamShift, ExamStatus, GradingRule, StudentExamStatus
from app.schemas.station import ChecklistOptionSchema


class PublishExamResponse(BaseModel):
    exam_id: int
    status: ExamStatus
    notified_count: int
    message: str


class StudentExamSummary(BaseModel):
    exam_id: int
    title: str
    academic_term: str
    discipline: str
    semester: str | None = None
    exam_date: date | None = None
    shift: ExamShift
    grading_rule: GradingRule
    target_scale: float
    student_status: StudentExamStatus
    stations_count: int
    total_score: float
    final_grade: float


class StudentMirrorItem(BaseModel):
    item_id: int
    prompt: str
    description: str | None = None
    evaluated_by_actor: bool
    is_annulled: bool
    expected_label: str
    expected_points: float
    selected_option_id: str | None = None
    selected_label: str
    selected_points: float
    options: list[ChecklistOptionSchema]


class StudentMirrorBlock(BaseModel):
    block_id: int
    title: str
    max_score: float | None = None
    items: list[StudentMirrorItem]


class StudentStationBulletin(BaseModel):
    station_id: int
    station_number: int
    title: str
    major_area: str | None = None
    competency: str | None = None
    clinical_case: str | None = None
    max_score: float
    evaluated: bool
    final_score: float
    eliminated: bool
    evaluated_at: datetime | None = None
    student_feedback: str | None = None
    blocks: list[StudentMirrorBlock]


class StudentExamBulletin(StudentExamSummary):
    stations: list[StudentStationBulletin]
