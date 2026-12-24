"""Enable direct database users

Revision ID: f7a1c9d4e2b6
Revises: c8f1a4d72e06
"""
from typing import Sequence, Union

from alembic import op

revision: str = "f7a1c9d4e2b6"
down_revision: Union[str, Sequence[str], None] = "c8f1a4d72e06"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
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
            v_user_id bigint;
        BEGIN
            IF v_raw_user IS NULL AND v_nonce IS NULL AND v_signature IS NULL THEN
                SELECT id INTO v_user_id
                FROM users
                WHERE is_active AND session_user = 'sdms_u_' || id
                LIMIT 1;
                RETURN COALESCE(v_user_id, 0);
            END IF;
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
