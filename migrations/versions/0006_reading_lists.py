"""Reading lists, chapters, ordered items, and reader context.

Revision ID: 0006
Revises: 0005
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # A new database may already have the tables from SQLModel.create_all().
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "reading_lists" not in tables:
        op.create_table(
            "reading_lists",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sqlite_autoincrement=True,
        )
    if "reading_list_chapters" not in tables:
        op.create_table(
            "reading_list_chapters",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("list_id", sa.Integer(), sa.ForeignKey("reading_lists.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.UniqueConstraint("list_id", "id"),
            sqlite_autoincrement=True,
        )
        op.create_index("ix_reading_list_chapters_list_id", "reading_list_chapters", ["list_id"])
    if "reading_list_items" not in tables:
        op.create_table(
            "reading_list_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("list_id", sa.Integer(), sa.ForeignKey("reading_lists.id", ondelete="CASCADE"), nullable=False),
            sa.Column("chapter_id", sa.Integer(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("comic_id", sa.Integer(), sa.ForeignKey("comics.id", ondelete="SET NULL"), nullable=True),
            sa.Column("saved_title", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(
                ["list_id", "chapter_id"],
                ["reading_list_chapters.list_id", "reading_list_chapters.id"],
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint("list_id", "position"),
            sa.UniqueConstraint("list_id", "comic_id"),
            sqlite_autoincrement=True,
        )
        op.create_index("ix_reading_list_items_comic_id", "reading_list_items", ["comic_id"])
    if "comic_reading_contexts" not in tables:
        op.create_table(
            "comic_reading_contexts",
            sa.Column("comic_id", sa.Integer(), sa.ForeignKey("comics.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("item_id", sa.Integer(), sa.ForeignKey("reading_list_items.id", ondelete="CASCADE"), nullable=False),
        )
        op.create_index("ix_comic_reading_contexts_item_id", "comic_reading_contexts", ["item_id"])


def downgrade() -> None:
    op.drop_table("comic_reading_contexts")
    op.drop_table("reading_list_items")
    op.drop_table("reading_list_chapters")
    op.drop_table("reading_lists")
