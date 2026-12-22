"""create exams, exam_staff and exam_students tables

Revision ID: 0002_exams
Revises: 0001_initial
Create Date: 2026-12-22 14:40:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_exams"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exams",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("academic_term", sa.String(length=32), nullable=False),
        sa.Column("discipline", sa.String(length=160), nullable=False),
        sa.Column("semester", sa.String(length=64), nullable=True),
        sa.Column("exam_date", sa.Date(), nullable=True),
        sa.Column(
            "shift",
            sa.Enum("MANHA", "TARDE", "UNICO", name="exam_shift"),
            nullable=False,
            server_default="UNICO",
        ),
        sa.Column(
            "station_duration_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("10"),
        ),
        sa.Column(
            "grading_rule",
            sa.Enum(
                "SIMPLE_AVERAGE",
                "WEIGHTED_AVERAGE",
                "SUM",
                "PROPORTIONAL_SCALE",
                name="grading_rule",
            ),
            nullable=False,
            server_default="SIMPLE_AVERAGE",
        ),
        sa.Column(
            "target_scale",
            sa.Float(),
            nullable=False,
            server_default=sa.text("10.0"),
        ),
        sa.Column(
            "floor_at_zero",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "OPEN", "CLOSED", "PUBLISHED", name="exam_status"),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_exams_id"), "exams", ["id"], unique=False)
    op.create_index(op.f("ix_exams_academic_term"), "exams", ["academic_term"], unique=False)
    op.create_index(op.f("ix_exams_status"), "exams", ["status"], unique=False)

    op.create_table(
        "exam_staff",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "staff_role",
            sa.Enum("COORDINATOR", "EDITOR", "EVALUATOR", name="staff_role"),
            nullable=False,
            server_default="EVALUATOR",
        ),
        sa.Column("assigned_station_number", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exam_id", "user_id", name="uq_exam_staff_exam_user"),
    )
    op.create_index(op.f("ix_exam_staff_id"), "exam_staff", ["id"], unique=False)
    op.create_index(op.f("ix_exam_staff_exam_id"), "exam_staff", ["exam_id"], unique=False)
    op.create_index(op.f("ix_exam_staff_user_id"), "exam_staff", ["user_id"], unique=False)

    op.create_table(
        "exam_students",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("ENROLLED", "ABSENT", name="student_exam_status"),
            nullable=False,
            server_default="ENROLLED",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exam_id", "user_id", name="uq_exam_student_exam_user"),
    )
    op.create_index(op.f("ix_exam_students_id"), "exam_students", ["id"], unique=False)
    op.create_index(op.f("ix_exam_students_exam_id"), "exam_students", ["exam_id"], unique=False)
    op.create_index(op.f("ix_exam_students_user_id"), "exam_students", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_exam_students_user_id"), table_name="exam_students")
    op.drop_index(op.f("ix_exam_students_exam_id"), table_name="exam_students")
    op.drop_index(op.f("ix_exam_students_id"), table_name="exam_students")
    op.drop_table("exam_students")

    op.drop_index(op.f("ix_exam_staff_user_id"), table_name="exam_staff")
    op.drop_index(op.f("ix_exam_staff_exam_id"), table_name="exam_staff")
    op.drop_index(op.f("ix_exam_staff_id"), table_name="exam_staff")
    op.drop_table("exam_staff")

    op.drop_index(op.f("ix_exams_status"), table_name="exams")
    op.drop_index(op.f("ix_exams_academic_term"), table_name="exams")
    op.drop_index(op.f("ix_exams_id"), table_name="exams")
    op.drop_table("exams")

    sa.Enum("ENROLLED", "ABSENT", name="student_exam_status").drop(
        op.get_bind(), checkfirst=True
    )
    sa.Enum("COORDINATOR", "EDITOR", "EVALUATOR", name="staff_role").drop(
        op.get_bind(), checkfirst=True
    )
    sa.Enum("DRAFT", "OPEN", "CLOSED", "PUBLISHED", name="exam_status").drop(
        op.get_bind(), checkfirst=True
    )
    sa.Enum(
        "SIMPLE_AVERAGE",
        "WEIGHTED_AVERAGE",
        "SUM",
        "PROPORTIONAL_SCALE",
        name="grading_rule",
    ).drop(op.get_bind(), checkfirst=True)
    sa.Enum("MANHA", "TARDE", "UNICO", name="exam_shift").drop(
        op.get_bind(), checkfirst=True
    )
