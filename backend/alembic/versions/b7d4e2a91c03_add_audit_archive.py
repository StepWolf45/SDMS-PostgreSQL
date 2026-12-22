"""Add audit archive timestamp

Revision ID: b7d4e2a91c03
Revises: 9c2f1a7b4d01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b7d4e2a91c03"
down_revision: Union[str, Sequence[str], None] = "9c2f1a7b4d01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "audit_events",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        schema="sdms",
    )
    op.create_index(
        "ix_audit_events_archived_at",
        "audit_events",
        ["archived_at"],
        schema="sdms",
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_archived_at", table_name="audit_events", schema="sdms")
    op.drop_column("audit_events", "archived_at", schema="sdms")
