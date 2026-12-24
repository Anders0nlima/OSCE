from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class StationBankItem(BaseModel):
    station_id: int
    exam_id: int
    exam_title: str
    academic_term: str
    discipline: str
    station_number: int
    title: str
    major_area: str | None = None
    system_name: str | None = None
    competency: str | None = None
    scenario: str | None = None
    clinical_case: str | None = None
    max_score: float
    blocks_count: int
    items_count: int
    attachments_count: int
    created_at: datetime


class StationBankResponse(BaseModel):
    items: list[StationBankItem]
    major_areas: list[str]
    systems: list[str]
    scenarios: list[str]
    disciplines: list[str]


class AreaPerformanceMetric(BaseModel):
    label: str
    stations_count: int
    evaluations_count: int
    average_percentage: float


class DifficultItemMetric(BaseModel):
    station_id: int
    station_title: str
    discipline: str
    academic_term: str
    prompt: str
    evaluations_count: int
    average_percentage: float


class InstitutionalExamItem(BaseModel):
    exam_id: int
    title: str
    academic_term: str
    discipline: str
    shift: str
    status: str
    stations_count: int
    students_count: int
    evaluated_students_count: int
    average_final_grade: float


class InstitutionalOverviewResponse(BaseModel):
    total_exams: int
    published_exams: int
    total_evaluations: int
    average_final_grade: float
    exams: list[InstitutionalExamItem]
    by_major_area: list[AreaPerformanceMetric]
    by_competency: list[AreaPerformanceMetric]
    difficult_items: list[DifficultItemMetric]
