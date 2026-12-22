"""create users and auth_codes tables

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-22 09:45:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("registration_number", sa.String(length=64), nullable=True),
        sa.Column(
            "role",
            sa.Enum("ADMIN", "PROFESSOR", "STUDENT", name="user_role"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(
        op.f("ix_users_registration_number"), "users", ["registration_number"], unique=True
    )

    op.create_table(
        "auth_codes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_auth_codes_id"), "auth_codes", ["id"], unique=False)
    op.create_index(op.f("ix_auth_codes_user_id"), "auth_codes", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_auth_codes_user_id"), table_name="auth_codes")
    op.drop_index(op.f("ix_auth_codes_id"), table_name="auth_codes")
    op.drop_table("auth_codes")
    op.drop_index(op.f("ix_users_registration_number"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_table("users")
    sa.Enum("ADMIN", "PROFESSOR", "STUDENT", name="user_role").drop(op.get_bind(), checkfirst=True)
