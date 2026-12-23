"""Allow deleted table registrations

Revision ID: c8f1a4d72e06
Revises: f4b7c1a92e05
"""
from typing import Sequence, Union

from alembic import op

revision: str = "c8f1a4d72e06"
down_revision: Union[str, Sequence[str], None] = "f4b7c1a92e05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_STATUSES = "('REGISTERED', 'SCANNING', 'SCANNED', 'CONFIGURED', 'PUBLISHED', 'ERROR')"
NEW_STATUSES = "('REGISTERED', 'SCANNING', 'SCANNED', 'CONFIGURED', 'PUBLISHED', 'ERROR', 'DELETED')"


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_registered_tables_status"), "registered_tables", type_="check", schema="sdms"
    )
    op.create_check_constraint(
        "ck_registered_tables_status",
        "registered_tables",
        f"status IN {NEW_STATUSES}",
        schema="sdms",
    )


def downgrade() -> None:
    op.execute("UPDATE sdms.registered_tables SET status = 'CONFIGURED' WHERE status = 'DELETED'")
    op.drop_constraint(
        op.f("ck_registered_tables_status"), "registered_tables", type_="check", schema="sdms"
    )
    op.create_check_constraint(
        "ck_registered_tables_status",
        "registered_tables",
        f"status IN {OLD_STATUSES}",
        schema="sdms",
    )
