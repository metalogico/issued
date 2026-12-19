"""Archive issues and persistent title corrections.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "archive_issues" not in tables:
        op.create_table(
            "archive_issues",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("path", sa.String(), nullable=False),
            sa.Column("error", sa.String(), nullable=False),
        )
        op.create_index("ix_archive_issues_path", "archive_issues", ["path"], unique=True)
    if "title_overrides" not in tables:
        op.create_table(
            "title_overrides",
            sa.Column("path", sa.String(), primary_key=True),
            sa.Column("title", sa.String(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("title_overrides")
    op.drop_table("archive_issues")
