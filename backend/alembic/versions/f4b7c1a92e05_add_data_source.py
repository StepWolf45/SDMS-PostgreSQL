"""Add configurable PostgreSQL source

Revision ID: f4b7c1a92e05
Revises: e5f3a9c2d704
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f4b7c1a92e05"
down_revision: Union[str, Sequence[str], None] = "e5f3a9c2d704"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_source_config",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("database_name", sa.String(length=63), nullable=False),
        sa.Column("admin_username", sa.String(length=64), nullable=False),
        sa.Column("admin_password_encrypted", sa.Text(), nullable=False),
        sa.Column("runtime_username", sa.String(length=64), nullable=False),
        sa.Column("runtime_password_encrypted", sa.Text(), nullable=False),
        sa.Column("sslmode", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_source_config")),
        schema="sdms",
    )
    op.add_column(
        "registered_tables",
        sa.Column("source_key", sa.String(length=16), server_default="default", nullable=False),
        schema="sdms",
    )
    op.drop_constraint(
        "uq_registered_tables_schema_name",
        "registered_tables",
        type_="unique",
        schema="sdms",
    )
    op.create_unique_constraint(
        "uq_registered_tables_source_schema_table",
        "registered_tables",
        ["source_key", "schema_name", "table_name"],
        schema="sdms",
    )
    op.create_index(
        "ix_registered_tables_source_key",
        "registered_tables",
        ["source_key"],
        schema="sdms",
    )


def downgrade() -> None:
    op.drop_index("ix_registered_tables_source_key", table_name="registered_tables", schema="sdms")
    op.drop_constraint(
        "uq_registered_tables_source_schema_table",
        "registered_tables",
        type_="unique",
        schema="sdms",
    )
    op.create_unique_constraint(
        "uq_registered_tables_schema_name",
        "registered_tables",
        ["schema_name", "table_name"],
        schema="sdms",
    )
    op.drop_column("registered_tables", "source_key", schema="sdms")
    op.drop_table("data_source_config", schema="sdms")
