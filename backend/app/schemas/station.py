from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.station import ChecklistItemType


class ChecklistOptionSchema(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    label: str = Field(..., min_length=1, max_length=120)
    points: float


class ChecklistItemInput(BaseModel):
    prompt: str = Field(..., min_length=1)
    description: str | None = None
    item_type: ChecklistItemType = ChecklistItemType.BINARY
    options: list[ChecklistOptionSchema] = Field(..., min_length=2)
    evaluated_by_actor: bool = False
    eliminatory_option_id: str | None = None

    @model_validator(mode="after")
    def validate_eliminatory_and_option_ids(self) -> "ChecklistItemInput":
        option_ids = [opt.id for opt in self.options]
        if len(set(option_ids)) != len(option_ids):
            raise ValueError("As opções de um item devem possuir IDs únicos.")
        if self.eliminatory_option_id and self.eliminatory_option_id not in option_ids:
            raise ValueError("A opção eliminatória deve existir na lista de opções do item.")
        return self


class ChecklistBlockInput(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    max_score: float | None = Field(default=None, ge=0)
    items: list[ChecklistItemInput] = Field(..., min_length=1)


class ChecklistPutPayload(BaseModel):
    blocks: list[ChecklistBlockInput] = Field(..., min_length=1)


class ChecklistItemPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    block_id: int
    order_index: int
    prompt: str
    description: str | None = None
    item_type: ChecklistItemType
    options: list[ChecklistOptionSchema]
    evaluated_by_actor: bool
    eliminatory_option_id: str | None = None
    is_annulled: bool


class ChecklistBlockPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    station_id: int
    order_index: int
    title: str
    max_score: float | None = None
    computed_max_score: float = 0.0
    items: list[ChecklistItemPublic] = []


class StationAttachmentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    station_id: int
    label: str | None = None
    filename: str
    content_type: str
    file_size: int
    created_at: datetime


class StationCreatePayload(BaseModel):
    station_number: int | None = Field(default=None, ge=1, le=50)
    title: str = Field(..., min_length=2, max_length=255)
    major_area: str | None = Field(default=None, max_length=120)
    system_name: str | None = Field(default=None, max_length=120)
    competency: str | None = Field(default=None, max_length=120)
    scenario: str | None = Field(default=None, max_length=120)
    clinical_case: str | None = Field(default=None, max_length=200)
    use_door_command: bool = True
    door_command: str | None = None
    use_desk_command: bool = True
    desk_command: str | None = None
    use_examiner_notes: bool = True
    examiner_notes: str | None = None
    use_actor_script: bool = False
    actor_script: str | None = None
    use_materials: bool = False
    materials_list: str | None = None
    weight: float = Field(default=1.0, gt=0, le=100)


class StationUpdatePayload(BaseModel):
    station_number: int | None = Field(default=None, ge=1, le=50)
    title: str | None = Field(default=None, min_length=2, max_length=255)
    major_area: str | None = Field(default=None, max_length=120)
    system_name: str | None = Field(default=None, max_length=120)
    competency: str | None = Field(default=None, max_length=120)
    scenario: str | None = Field(default=None, max_length=120)
    clinical_case: str | None = Field(default=None, max_length=200)
    use_door_command: bool | None = None
    door_command: str | None = None
    use_desk_command: bool | None = None
    desk_command: str | None = None
    use_examiner_notes: bool | None = None
    examiner_notes: str | None = None
    use_actor_script: bool | None = None
    actor_script: str | None = None
    use_materials: bool | None = None
    materials_list: str | None = None
    weight: float | None = Field(default=None, gt=0, le=100)


class StationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    station_number: int
    title: str
    major_area: str | None = None
    system_name: str | None = None
    competency: str | None = None
    scenario: str | None = None
    clinical_case: str | None = None
    use_door_command: bool
    door_command: str | None = None
    use_desk_command: bool
    desk_command: str | None = None
    use_examiner_notes: bool
    examiner_notes: str | None = None
    use_actor_script: bool
    actor_script: str | None = None
    use_materials: bool
    materials_list: str | None = None
    weight: float
    max_score: float = 0.0
    created_at: datetime
    updated_at: datetime
    attachments: list[StationAttachmentPublic] = []
    checklist_blocks: list[ChecklistBlockPublic] = []


class ReadinessIssue(BaseModel):
    step: Literal["basic", "staff", "students", "stations"]
    message: str


class ExamReadinessResponse(BaseModel):
    exam_id: int
    is_ready: bool
    stations_count: int
    students_count: int
    staff_count: int
    issues: list[ReadinessIssue]
