"""Create masking and access functions

Revision ID: 9c2f1a7b4d01
Revises: 2168fde403a4
"""
from typing import Sequence, Union

from alembic import op

revision: str = "9c2f1a7b4d01"
down_revision: Union[str, Sequence[str], None] = "2168fde403a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS sdms_secure")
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
    op.execute(
        r"""
        CREATE OR REPLACE FUNCTION sdms.mask_text(
            p_value text,
            p_function text,
            p_params jsonb DEFAULT '{}'::jsonb
        )
        RETURNS text
        LANGUAGE plpgsql
        IMMUTABLE
        AS $$
        DECLARE
            v_start integer := greatest(0, COALESCE((p_params->>'keep_start')::integer, 0));
            v_end integer := greatest(0, COALESCE((p_params->>'keep_end')::integer, 0));
            v_digits text;
            v_number numeric;
            v_noise integer;
        BEGIN
            IF p_value IS NULL THEN
                RETURN NULL;
            END IF;
            CASE COALESCE(p_function, 'FULL')
                WHEN 'FULL' THEN
                    RETURN COALESCE(p_params->>'replacement', '***');
                WHEN 'NULL' THEN
                    RETURN NULL;
                WHEN 'PARTIAL' THEN
                    IF length(p_value) <= v_start + v_end THEN
                        RETURN repeat('*', length(p_value));
                    END IF;
                    RETURN left(p_value, v_start) || '***' || right(p_value, v_end);
                WHEN 'EMAIL' THEN
                    IF position('@' IN p_value) = 0 THEN
                        RETURN '***';
                    END IF;
                    RETURN left(p_value, 1) || '***' || substr(p_value, position('@' IN p_value));
                WHEN 'PHONE' THEN
                    v_digits := regexp_replace(p_value, '\D', '', 'g');
                    RETURN '***-***-' || right(v_digits, 4);
                WHEN 'CARD' THEN
                    v_digits := regexp_replace(p_value, '\D', '', 'g');
                    RETURN '**** **** **** ' || right(v_digits, 4);
                WHEN 'DATE_YEAR' THEN
                    RETURN left(p_value::date::text, 4) || '-01-01';
                WHEN 'DATE_SHIFT' THEN
                    RETURN (p_value::date + COALESCE((p_params->>'days')::integer, 0))::text;
                WHEN 'NUMERIC_NOISE' THEN
                    v_number := p_value::numeric;
                    v_noise := mod(abs(('x' || substr(md5(p_value), 1, 7))::bit(28)::integer), 11) - 5;
                    RETURN round(v_number + v_number * v_noise / 100.0, 2)::text;
                WHEN 'HASH' THEN
                    RETURN encode(sha256((COALESCE(p_params->>'salt', 'sdms') || p_value)::bytea), 'hex');
                WHEN 'PSEUDONYM' THEN
                    RETURN 'ref_' || substr(encode(sha256((COALESCE(p_params->>'salt', 'sdms') || p_value)::bytea), 'hex'), 1, 12);
                ELSE
                    RETURN '***';
            END CASE;
        EXCEPTION WHEN OTHERS THEN
            RETURN '***';
        END
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sdms.table_allowed(p_table_id bigint)
        RETURNS boolean
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = sdms, pg_catalog
        AS $$
        DECLARE
            v_user_id bigint := sdms.current_user_id();
            v_role_id bigint;
            v_allowed boolean;
        BEGIN
            SELECT data_role_id INTO v_role_id
            FROM users
            WHERE id = v_user_id AND is_active;
            IF NOT FOUND OR NOT EXISTS (
                SELECT 1 FROM registered_tables WHERE id = p_table_id AND status = 'PUBLISHED'
            ) THEN
                RETURN false;
            END IF;
            SELECT allowed INTO v_allowed
            FROM table_access
            WHERE table_id = p_table_id AND user_id = v_user_id;
            IF FOUND THEN
                RETURN v_allowed;
            END IF;
            IF v_role_id IS NOT NULL THEN
                SELECT allowed INTO v_allowed
                FROM table_access
                WHERE table_id = p_table_id AND role_id = v_role_id;
                IF FOUND THEN
                    RETURN v_allowed;
                END IF;
            END IF;
            RETURN false;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sdms.row_matches_policies(p_table_id bigint, p_row jsonb)
        RETURNS boolean
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = sdms, pg_catalog
        AS $$
        DECLARE
            v_user_id bigint := sdms.current_user_id();
            v_role_id bigint;
            v_user_scope boolean;
            v_policy record;
            v_column text;
            v_actual text;
            v_actual_json jsonb;
            v_matches boolean;
        BEGIN
            SELECT data_role_id INTO v_role_id FROM users WHERE id = v_user_id AND is_active;
            IF NOT FOUND THEN
                RETURN false;
            END IF;
            SELECT EXISTS (
                SELECT 1 FROM row_policies WHERE table_id = p_table_id AND user_id = v_user_id
            ) INTO v_user_scope;
            IF NOT v_user_scope AND NOT EXISTS (
                SELECT 1 FROM row_policies WHERE table_id = p_table_id AND role_id = v_role_id
            ) THEN
                RETURN false;
            END IF;
            FOR v_policy IN
                SELECT * FROM row_policies
                WHERE table_id = p_table_id
                  AND CASE WHEN v_user_scope THEN user_id = v_user_id ELSE role_id = v_role_id END
            LOOP
                IF v_policy.operator = 'ALL' THEN
                    CONTINUE;
                END IF;
                SELECT column_name INTO v_column FROM table_columns WHERE id = v_policy.column_id;
                IF NOT FOUND THEN
                    RETURN false;
                END IF;
                v_actual := p_row ->> v_column;
                v_actual_json := p_row -> v_column;
                BEGIN
                    CASE v_policy.operator
                        WHEN 'CURRENT_USER' THEN
                            v_matches := v_actual::bigint = v_user_id;
                        WHEN 'IS_NULL' THEN
                            v_matches := v_actual IS NULL;
                        WHEN 'IS_NOT_NULL' THEN
                            v_matches := v_actual IS NOT NULL;
                        WHEN 'IN' THEN
                            v_matches := EXISTS (
                                SELECT 1 FROM jsonb_array_elements(v_policy.value) AS item
                                WHERE item #>> '{}' = v_actual
                            );
                        WHEN 'EQ', 'NE' THEN
                            IF jsonb_typeof(v_actual_json) = 'number' OR jsonb_typeof(v_policy.value) = 'number' THEN
                                v_matches := v_actual::numeric = (v_policy.value #>> '{}')::numeric;
                            ELSE
                                v_matches := v_actual = (v_policy.value #>> '{}');
                            END IF;
                            IF v_policy.operator = 'NE' THEN
                                v_matches := NOT v_matches;
                            END IF;
                        WHEN 'LT', 'LE', 'GT', 'GE' THEN
                            IF jsonb_typeof(v_actual_json) = 'number' OR jsonb_typeof(v_policy.value) = 'number' THEN
                                CASE v_policy.operator
                                    WHEN 'LT' THEN v_matches := v_actual::numeric < (v_policy.value #>> '{}')::numeric;
                                    WHEN 'LE' THEN v_matches := v_actual::numeric <= (v_policy.value #>> '{}')::numeric;
                                    WHEN 'GT' THEN v_matches := v_actual::numeric > (v_policy.value #>> '{}')::numeric;
                                    WHEN 'GE' THEN v_matches := v_actual::numeric >= (v_policy.value #>> '{}')::numeric;
                                END CASE;
                            ELSE
                                CASE v_policy.operator
                                    WHEN 'LT' THEN v_matches := v_actual < (v_policy.value #>> '{}');
                                    WHEN 'LE' THEN v_matches := v_actual <= (v_policy.value #>> '{}');
                                    WHEN 'GT' THEN v_matches := v_actual > (v_policy.value #>> '{}');
                                    WHEN 'GE' THEN v_matches := v_actual >= (v_policy.value #>> '{}');
                                END CASE;
                            END IF;
                        ELSE
                            v_matches := false;
                    END CASE;
                EXCEPTION WHEN OTHERS THEN
                    RETURN false;
                END;
                IF NOT COALESCE(v_matches, false) THEN
                    RETURN false;
                END IF;
            END LOOP;
            RETURN true;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sdms.row_allowed(p_table_id bigint, p_row jsonb)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = sdms, pg_catalog
        AS $$
            SELECT sdms.table_allowed(p_table_id) AND sdms.row_matches_policies(p_table_id, p_row)
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sdms.mask_column(p_column_id bigint, p_value text)
        RETURNS text
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = sdms, pg_catalog
        AS $$
        DECLARE
            v_user_id bigint := sdms.current_user_id();
            v_role_id bigint;
            v_sensitivity text;
            v_default_function text;
            v_default_params jsonb;
            v_mode text;
            v_function text;
            v_params jsonb;
        BEGIN
            SELECT c.sensitivity_code, s.default_mask_function, s.default_mask_params, u.data_role_id
            INTO v_sensitivity, v_default_function, v_default_params, v_role_id
            FROM table_columns c
            LEFT JOIN sensitivity_types s ON s.code = c.sensitivity_code
            CROSS JOIN users u
            WHERE c.id = p_column_id AND u.id = v_user_id AND u.is_active;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;
            SELECT access_mode, mask_function, mask_params INTO v_mode, v_function, v_params
            FROM column_policies WHERE column_id = p_column_id AND user_id = v_user_id;
            IF NOT FOUND AND v_role_id IS NOT NULL THEN
                SELECT access_mode, mask_function, mask_params INTO v_mode, v_function, v_params
                FROM column_policies WHERE column_id = p_column_id AND role_id = v_role_id;
            END IF;
            IF v_mode IS NULL THEN
                IF v_sensitivity IS NULL THEN
                    RETURN p_value;
                END IF;
                v_mode := 'MASK';
                v_function := v_default_function;
                v_params := v_default_params;
            END IF;
            IF v_mode = 'ORIGINAL' THEN
                RETURN p_value;
            END IF;
            IF v_mode = 'HIDE' THEN
                RETURN NULL;
            END IF;
            RETURN sdms.mask_text(p_value, COALESCE(v_function, 'FULL'), COALESCE(v_params, '{}'::jsonb));
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS sdms_secure CASCADE")
    op.execute("DROP FUNCTION IF EXISTS sdms.mask_column(bigint, text) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS sdms.row_allowed(bigint, jsonb) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS sdms.row_matches_policies(bigint, jsonb) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS sdms.table_allowed(bigint) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS sdms.mask_text(text, text, jsonb) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS sdms.current_user_id() CASCADE")
