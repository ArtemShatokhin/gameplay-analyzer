"""games: a game per recording for the UI's games screen

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "games",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("icon_key", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.add_column("videos", sa.Column("game_id", sa.String(length=32), nullable=True))
    op.create_index(op.f("ix_videos_game_id"), "videos", ["game_id"], unique=False)
    op.create_foreign_key("videos_game_id_fkey", "videos", "games", ["game_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("videos_game_id_fkey", "videos", type_="foreignkey")
    op.drop_index(op.f("ix_videos_game_id"), table_name="videos")
    op.drop_column("videos", "game_id")
    op.drop_table("games")
