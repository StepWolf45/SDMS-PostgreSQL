"""Sign application user context

Revision ID: e5f3a9c2d704
Revises: b7d4e2a91c03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e5f3a9c2d704"
down_revision: Union[str, Sequence[str], None] = "b7d4e2a91c03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.create_table(
        "context_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("secret", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_context_keys")),
        schema="sdms",
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sdms.current_user_id()
        RETURNS bigint
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = sdms, pg_catalog
        AS $$
        DECLARE
            v_raw_user text := NULLIF(current_setting('sdms.current_user_id', true), '');
            v_nonce text := NULLIF(current_setting('sdms.context_nonce', true), '');
            v_signature text := NULLIF(current_setting('sdms.context_signature', true), '');
            v_secret text;
        BEGIN
            IF v_raw_user IS NULL OR v_nonce IS NULL OR v_signature IS NULL THEN
                RETURN 0;
            END IF;
            SELECT secret INTO v_secret FROM context_keys ORDER BY id LIMIT 1;
            IF NOT FOUND OR encode(public.hmac((v_raw_user || ':' || v_nonce)::bytea, v_secret::bytea, 'sha256'), 'hex') != v_signature THEN
                RETURN 0;
            END IF;
            RETURN v_raw_user::bigint;
        EXCEPTION WHEN OTHERS THEN
            RETURN 0;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sdms.current_user_id()
        RETURNS bigint
        LANGUAGE sql
        STABLE
        AS $$
            SELECT COALESCE(NULLIF(current_setting('sdms.current_user_id', true), '')::bigint, 0)
        $$
        """
    )
    op.drop_table("context_keys", schema="sdms")
