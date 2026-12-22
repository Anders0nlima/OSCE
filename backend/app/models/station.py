from datetime import UTC, datetime
import enum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ChecklistItemType(str, enum.Enum):
    """Tipo visual do item no construtor de checklist."""

    BINARY = "BINARY"
    GRADED = "GRADED"


class Station(Base):
    """Estacao pratica pertencente a um OSCE."""

    __tablename__ = "stations"
    __table_args__ = (
        UniqueConstraint("exam_id", "station_number", name="uq_station_exam_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    station_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)

    # Metadados do Blueprint
    major_area: Mapped[str | None] = mapped_column(String(120), nullable=True)
    system_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    competency: Mapped[str | None] = mapped_column(String(120), nullable=True)
    scenario: Mapped[str | None] = mapped_column(String(120), nullable=True)
    clinical_case: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Componentes ativaveis da estacao
    use_door_command: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    door_command: Mapped[str | None] = mapped_column(Text, nullable=True)

    use_desk_command: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    desk_command: Mapped[str | None] = mapped_column(Text, nullable=True)

    use_examiner_notes: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    examiner_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    use_actor_script: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actor_script: Mapped[str | None] = mapped_column(Text, nullable=True)

    use_materials: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    materials_list: Mapped[str | None] = mapped_column(Text, nullable=True)

    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    exam = relationship("Exam", back_populates="stations")
    attachments = relationship(
        "StationAttachment", back_populates="station", cascade="all, delete-orphan"
    )
    checklist_blocks = relationship(
        "ChecklistBlock",
        back_populates="station",
        cascade="all, delete-orphan",
        order_by="ChecklistBlock.order_index",
    )


class StationAttachment(Base):
    """Arquivo de apoio (exames, ECG, RX, receituarios) anexado a uma estacao."""

    __tablename__ = "station_attachments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    station = relationship("Station", back_populates="attachments")


class ChecklistBlock(Base):
    """Bloco de competencia do checklist (com teto maximo opcional)."""

    __tablename__ = "checklist_blocks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    station = relationship("Station", back_populates="checklist_blocks")
    items = relationship(
        "ChecklistItem",
        back_populates="block",
        cascade="all, delete-orphan",
        order_by="ChecklistItem.order_index",
    )


class ChecklistItem(Base):
    """Quesito individual do checklist com opcoes e pontuacoes flexiveis."""

    __tablename__ = "checklist_items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    block_id: Mapped[int] = mapped_column(
        ForeignKey("checklist_blocks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    item_type: Mapped[ChecklistItemType] = mapped_column(
        Enum(ChecklistItemType, name="checklist_item_type"),
        nullable=False,
        default=ChecklistItemType.BINARY,
    )
    options: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    evaluated_by_actor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    eliminatory_option_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_annulled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    block = relationship("ChecklistBlock", back_populates="items")
