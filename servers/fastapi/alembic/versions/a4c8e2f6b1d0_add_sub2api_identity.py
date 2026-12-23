"""add Sub2API identity fields

Revision ID: a4c8e2f6b1d0
Revises: 026c0ba8b35c
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a4c8e2f6b1d0"
down_revision: Union[str, None] = "026c0ba8b35c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return table_name in inspector.get_table_names() and column_name in {
        column["name"] for column in inspector.get_columns(table_name)
    }


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("user"):
        return
    if not _has_column("user", "sub2api_subject"):
        op.add_column("user", sa.Column("sub2api_subject", sa.String(length=255), nullable=True))
        op.create_index("ix_user_sub2api_subject", "user", ["sub2api_subject"], unique=True)
    if not _has_column("user", "sub2api_grant"):
        op.add_column("user", sa.Column("sub2api_grant", sa.String(length=512), nullable=True))


def downgrade() -> None:
    if _has_column("user", "sub2api_grant"):
        op.drop_column("user", "sub2api_grant")
    if _has_column("user", "sub2api_subject"):
        op.drop_index("ix_user_sub2api_subject", table_name="user")
        op.drop_column("user", "sub2api_subject")
