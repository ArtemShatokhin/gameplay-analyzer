"""conversations: the chat about a run (the chat is its own graph). A model or tool call now belongs to a step run
or to a conversation.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CALL_TABLES = ("model_calls", "tool_calls")


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("job_id", sa.String(length=32), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("start", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_conversations_job_id"), "conversations", ["job_id"], unique=False)
    for table in CALL_TABLES:
        op.alter_column(table, "step_run_id", existing_type=sa.Integer(), nullable=True)
        op.add_column(table, sa.Column("conversation_id", sa.String(length=32), nullable=True))
        op.create_index(op.f(f"ix_{table}_conversation_id"), table, ["conversation_id"], unique=False)
        op.create_foreign_key(
            f"{table}_conversation_id_fkey", table, "conversations", ["conversation_id"], ["id"], ondelete="CASCADE"
        )


def downgrade() -> None:
    for table in CALL_TABLES:
        op.execute(sa.text(f"DELETE FROM {table} WHERE step_run_id IS NULL"))
        op.drop_constraint(f"{table}_conversation_id_fkey", table, type_="foreignkey")
        op.drop_index(op.f(f"ix_{table}_conversation_id"), table_name=table)
        op.drop_column(table, "conversation_id")
        op.alter_column(table, "step_run_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index(op.f("ix_conversations_job_id"), table_name="conversations")
    op.drop_table("conversations")
