"""Store issue numbers collected in a comic.

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Fresh databases may already have this column from SQLModel.create_all().
    columns = sa.inspect(op.get_bind()).get_columns("metadata")
    if not any(column["name"] == "collects" for column in columns):
        op.add_column("metadata", sa.Column("collects", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("metadata", "collects")
