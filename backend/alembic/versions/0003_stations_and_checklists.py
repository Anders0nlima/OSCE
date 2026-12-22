"""create stations, attachments and checklist tables

Revision ID: 0003_stations
Revises: 0002_exams
Create Date: 2026-12-22 15:10:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_stations"
down_revision: Union[str, None] = "0002_exams"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("station_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("major_area", sa.String(length=120), nullable=True),
        sa.Column("system_name", sa.String(length=120), nullable=True),
        sa.Column("competency", sa.String(length=120), nullable=True),
        sa.Column("scenario", sa.String(length=120), nullable=True),
        sa.Column("clinical_case", sa.String(length=200), nullable=True),
        sa.Column(
            "use_door_command",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("door_command", sa.Text(), nullable=True),
        sa.Column(
            "use_desk_command",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("desk_command", sa.Text(), nullable=True),
        sa.Column(
            "use_examiner_notes",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("examiner_notes", sa.Text(), nullable=True),
        sa.Column(
            "use_actor_script",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("actor_script", sa.Text(), nullable=True),
        sa.Column(
            "use_materials",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("materials_list", sa.Text(), nullable=True),
        sa.Column("weight", sa.Float(), nullable=False, server_default=sa.text("1.0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exam_id", "station_number", name="uq_station_exam_number"),
    )
    op.create_index(op.f("ix_stations_id"), "stations", ["id"], unique=False)
    op.create_index(op.f("ix_stations_exam_id"), "stations", ["exam_id"], unique=False)

    op.create_table(
        "station_attachments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("station_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["station_id"], ["stations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_station_attachments_id"), "station_attachments", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_station_attachments_station_id"),
        "station_attachments",
        ["station_id"],
        unique=False,
    )

    op.create_table(
        "checklist_blocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("station_id", sa.Integer(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("max_score", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["station_id"], ["stations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_checklist_blocks_id"), "checklist_blocks", ["id"], unique=False)
    op.create_index(
        op.f("ix_checklist_blocks_station_id"),
        "checklist_blocks",
        ["station_id"],
        unique=False,
    )

    op.create_table(
        "checklist_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("block_id", sa.Integer(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "item_type",
            sa.Enum("BINARY", "GRADED", name="checklist_item_type"),
            nullable=False,
            server_default="BINARY",
        ),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column(
            "evaluated_by_actor",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("eliminatory_option_id", sa.String(length=64), nullable=True),
        sa.Column(
            "is_annulled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.ForeignKeyConstraint(["block_id"], ["checklist_blocks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_checklist_items_id"), "checklist_items", ["id"], unique=False)
    op.create_index(
        op.f("ix_checklist_items_block_id"), "checklist_items", ["block_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_checklist_items_block_id"), table_name="checklist_items")
    op.drop_index(op.f("ix_checklist_items_id"), table_name="checklist_items")
    op.drop_table("checklist_items")

    op.drop_index(op.f("ix_checklist_blocks_station_id"), table_name="checklist_blocks")
    op.drop_index(op.f("ix_checklist_blocks_id"), table_name="checklist_blocks")
    op.drop_table("checklist_blocks")

    op.drop_index(op.f("ix_station_attachments_station_id"), table_name="station_attachments")
    op.drop_index(op.f("ix_station_attachments_id"), table_name="station_attachments")
    op.drop_table("station_attachments")

    op.drop_index(op.f("ix_stations_exam_id"), table_name="stations")
    op.drop_index(op.f("ix_stations_id"), table_name="stations")
    op.drop_table("stations")

    sa.Enum("BINARY", "GRADED", name="checklist_item_type").drop(
        op.get_bind(), checkfirst=True
    )
