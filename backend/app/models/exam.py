from datetime import UTC, date, datetime
import enum

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ExamStatus(str, enum.Enum):
    """Ciclo de vida de uma avaliacao OSCE."""

    DRAFT = "DRAFT"
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PUBLISHED = "PUBLISHED"


class ExamShift(str, enum.Enum):
    """Turno da avaliacao (cada turno e um OSCE separado)."""

    MANHA = "MANHA"
    TARDE = "TARDE"
    UNICO = "UNICO"


class GradingRule(str, enum.Enum):
    """Regra de composicao da nota final do estudante."""

    SIMPLE_AVERAGE = "SIMPLE_AVERAGE"
    WEIGHTED_AVERAGE = "WEIGHTED_AVERAGE"
    SUM = "SUM"
    PROPORTIONAL_SCALE = "PROPORTIONAL_SCALE"


class StaffRole(str, enum.Enum):
    """Papel de cada professor dentro de um OSCE."""

    COORDINATOR = "COORDINATOR"
    EDITOR = "EDITOR"
    EVALUATOR = "EVALUATOR"


class StudentExamStatus(str, enum.Enum):
    """Situacao do estudante inscrito no OSCE."""

    ENROLLED = "ENROLLED"
    ABSENT = "ABSENT"


class Exam(Base):
    """Avaliacao pratica no formato OSCE."""

    __tablename__ = "exams"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    academic_term: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    discipline: Mapped[str] = mapped_column(String(160), nullable=False)
    semester: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    shift: Mapped[ExamShift] = mapped_column(
        Enum(ExamShift, name="exam_shift"), nullable=False, default=ExamShift.UNICO
    )
    station_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    grading_rule: Mapped[GradingRule] = mapped_column(
        Enum(GradingRule, name="grading_rule"),
        nullable=False,
        default=GradingRule.SIMPLE_AVERAGE,
    )
    target_scale: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    floor_at_zero: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[ExamStatus] = mapped_column(
        Enum(ExamStatus, name="exam_status"), nullable=False, default=ExamStatus.DRAFT, index=True
    )
    created_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    created_by = relationship("User", foreign_keys=[created_by_id])
    staff_members = relationship(
        "ExamStaff", back_populates="exam", cascade="all, delete-orphan"
    )
    enrolled_students = relationship(
        "ExamStudent", back_populates="exam", cascade="all, delete-orphan"
    )
    stations = relationship(
        "Station",
        back_populates="exam",
        cascade="all, delete-orphan",
        order_by="Station.station_number",
    )


class ExamStaff(Base):
    """Vinculo entre professor e OSCE com papel e estacao opcional."""

    __tablename__ = "exam_staff"
    __table_args__ = (UniqueConstraint("exam_id", "user_id", name="uq_exam_staff_exam_user"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    staff_role: Mapped[StaffRole] = mapped_column(
        Enum(StaffRole, name="staff_role"), nullable=False, default=StaffRole.EVALUATOR
    )
    assigned_station_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    exam = relationship("Exam", back_populates="staff_members")
    user = relationship("User")


class ExamStudent(Base):
    """Estudante vinculado a um OSCE."""

    __tablename__ = "exam_students"
    __table_args__ = (UniqueConstraint("exam_id", "user_id", name="uq_exam_student_exam_user"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[StudentExamStatus] = mapped_column(
        Enum(StudentExamStatus, name="student_exam_status"),
        nullable=False,
        default=StudentExamStatus.ENROLLED,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    exam = relationship("Exam", back_populates="enrolled_students")
    user = relationship("User")
