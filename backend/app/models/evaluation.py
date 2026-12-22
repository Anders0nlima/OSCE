from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Evaluation(Base):
    """Registro individual de avaliacao de um estudante em uma estacao."""

    __tablename__ = "evaluations"
    __table_args__ = (
        UniqueConstraint(
            "exam_id",
            "station_id",
            "student_id",
            name="uq_evaluation_exam_station_student",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evaluator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    client_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )

    # Respostas originais capturadas em sala (nunca sobrescritas em revisoes)
    raw_answers: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    # Respostas vigentes apos eventuais revisoes de gabarito (Fase 5)
    current_answers: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)

    raw_score: Mapped[float] = mapped_column(Float, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, nullable=False)
    eliminated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    student_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    exam = relationship("Exam")
    station = relationship("Station")
    student = relationship("User", foreign_keys=[student_id])
    evaluator = relationship("User", foreign_keys=[evaluator_id])
