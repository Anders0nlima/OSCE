"""create evaluations table

Revision ID: 0004_evaluations
Revises: 0003_stations
Create Date: 2026-12-22 15:40:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_evaluations"
down_revision: Union[str, None] = "0003_stations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "evaluations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("station_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("evaluator_id", sa.Integer(), nullable=False),
        sa.Column("client_uuid", sa.String(length=64), nullable=False),
        sa.Column("raw_answers", sa.JSON(), nullable=False),
        sa.Column("current_answers", sa.JSON(), nullable=False),
        sa.Column("raw_score", sa.Float(), nullable=False),
        sa.Column("final_score", sa.Float(), nullable=False),
        sa.Column(
            "eliminated",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("student_feedback", sa.Text(), nullable=True),
        sa.Column("internal_note", sa.Text(), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["station_id"], ["stations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evaluator_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "exam_id",
            "station_id",
            "student_id",
            name="uq_evaluation_exam_station_student",
        ),
    )
    op.create_index(op.f("ix_evaluations_id"), "evaluations", ["id"], unique=False)
    op.create_index(op.f("ix_evaluations_exam_id"), "evaluations", ["exam_id"], unique=False)
    op.create_index(
        op.f("ix_evaluations_station_id"), "evaluations", ["station_id"], unique=False
    )
    op.create_index(
        op.f("ix_evaluations_student_id"), "evaluations", ["student_id"], unique=False
    )
    op.create_index(
        op.f("ix_evaluations_evaluator_id"), "evaluations", ["evaluator_id"], unique=False
    )
    op.create_index(
        op.f("ix_evaluations_client_uuid"), "evaluations", ["client_uuid"], unique=True
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_evaluations_client_uuid"), table_name="evaluations")
    op.drop_index(op.f("ix_evaluations_evaluator_id"), table_name="evaluations")
    op.drop_index(op.f("ix_evaluations_student_id"), table_name="evaluations")
    op.drop_index(op.f("ix_evaluations_station_id"), table_name="evaluations")
    op.drop_index(op.f("ix_evaluations_exam_id"), table_name="evaluations")
    op.drop_index(op.f("ix_evaluations_id"), table_name="evaluations")
    op.drop_table("evaluations")
