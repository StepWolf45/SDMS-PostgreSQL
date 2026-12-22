"""Create metadata schema

Revision ID: 2168fde403a4
Revises: 
Create Date: 2026-12-22 21:44:41.569642
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '2168fde403a4'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS sdms")
    op.create_table('data_roles',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_data_roles')),
    sa.UniqueConstraint('name', name=op.f('uq_data_roles_name')),
    schema='sdms'
    )
    op.create_table('sensitivity_types',
    sa.Column('code', sa.String(length=32), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('default_level', sa.Integer(), nullable=False),
    sa.Column('default_mask_function', sa.String(length=32), nullable=False),
    sa.Column('default_mask_params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.PrimaryKeyConstraint('code', name=op.f('pk_sensitivity_types')),
    schema='sdms'
    )
    op.create_table('users',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=False),
    sa.Column('full_name', sa.String(length=200), nullable=False),
    sa.Column('system_role', sa.String(length=16), nullable=False),
    sa.Column('data_role_id', sa.BigInteger(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("system_role IN ('ADMIN', 'USER')", name=op.f('ck_users_system_role')),
    sa.ForeignKeyConstraint(['data_role_id'], ['sdms.data_roles.id'], name=op.f('fk_users_data_role_id_data_roles'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('username', name=op.f('uq_users_username')),
    schema='sdms'
    )
    op.create_table('registered_tables',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('schema_name', sa.String(length=63), nullable=False),
    sa.Column('table_name', sa.String(length=63), nullable=False),
    sa.Column('display_name', sa.String(length=200), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('view_schema', sa.String(length=63), nullable=False),
    sa.Column('view_name', sa.String(length=63), nullable=False),
    sa.Column('schema_signature', sa.String(length=64), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('REGISTERED', 'SCANNING', 'SCANNED', 'CONFIGURED', 'PUBLISHED', 'ERROR')", name=op.f('ck_registered_tables_status')),
    sa.ForeignKeyConstraint(['created_by'], ['sdms.users.id'], name=op.f('fk_registered_tables_created_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_registered_tables')),
    sa.UniqueConstraint('schema_name', 'table_name', name=op.f('uq_registered_tables_schema_name')),
    sa.UniqueConstraint('view_name', name=op.f('uq_registered_tables_view_name')),
    schema='sdms'
    )
    op.create_table('session_tokens',
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('csrf_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['sdms.users.id'], name=op.f('fk_session_tokens_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash', name=op.f('pk_session_tokens')),
    schema='sdms'
    )
    op.create_table('audit_events',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('outcome', sa.String(length=16), nullable=False),
    sa.Column('table_id', sa.BigInteger(), nullable=True),
    sa.Column('object_type', sa.String(length=32), nullable=True),
    sa.Column('object_id', sa.String(length=100), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('ip_address', sa.String(length=64), nullable=True),
    sa.Column('request_id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['table_id'], ['sdms.registered_tables.id'], name=op.f('fk_audit_events_table_id_registered_tables'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['sdms.users.id'], name=op.f('fk_audit_events_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_events')),
    schema='sdms'
    )
    op.create_index('ix_audit_events_occurred_at', 'audit_events', ['occurred_at'], unique=False, schema='sdms')
    op.create_index('ix_audit_events_table_id', 'audit_events', ['table_id'], unique=False, schema='sdms')
    op.create_index('ix_audit_events_user_id', 'audit_events', ['user_id'], unique=False, schema='sdms')
    op.create_table('discovery_scans',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('table_id', sa.BigInteger(), nullable=False),
    sa.Column('started_by', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('sample_size', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.CheckConstraint("status IN ('RUNNING', 'COMPLETED', 'FAILED')", name=op.f('ck_discovery_scans_status')),
    sa.ForeignKeyConstraint(['started_by'], ['sdms.users.id'], name=op.f('fk_discovery_scans_started_by_users')),
    sa.ForeignKeyConstraint(['table_id'], ['sdms.registered_tables.id'], name=op.f('fk_discovery_scans_table_id_registered_tables'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_discovery_scans')),
    schema='sdms'
    )
    op.create_table('table_access',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('table_id', sa.BigInteger(), nullable=False),
    sa.Column('role_id', sa.BigInteger(), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('allowed', sa.Boolean(), nullable=False),
    sa.CheckConstraint('(role_id IS NOT NULL AND user_id IS NULL) OR (role_id IS NULL AND user_id IS NOT NULL)', name=op.f('ck_table_access_scope')),
    sa.ForeignKeyConstraint(['role_id'], ['sdms.data_roles.id'], name=op.f('fk_table_access_role_id_data_roles'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['table_id'], ['sdms.registered_tables.id'], name=op.f('fk_table_access_table_id_registered_tables'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['sdms.users.id'], name=op.f('fk_table_access_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_table_access')),
    schema='sdms'
    )
    op.create_table('table_columns',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('table_id', sa.BigInteger(), nullable=False),
    sa.Column('ordinal_position', sa.Integer(), nullable=False),
    sa.Column('column_name', sa.String(length=63), nullable=False),
    sa.Column('data_type', sa.String(length=100), nullable=False),
    sa.Column('is_nullable', sa.Boolean(), nullable=False),
    sa.Column('is_primary_key', sa.Boolean(), nullable=False),
    sa.Column('classification_status', sa.String(length=16), nullable=False),
    sa.Column('sensitivity_code', sa.String(length=32), nullable=True),
    sa.Column('sensitivity_level', sa.Integer(), nullable=False),
    sa.Column('detection_confidence', sa.Float(), nullable=False),
    sa.Column('detection_reason', sa.Text(), nullable=False),
    sa.Column('match_ratio', sa.Float(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.CheckConstraint("classification_status IN ('UNREVIEWED', 'CONFIRMED', 'NOT_SENSITIVE')", name=op.f('ck_table_columns_classification_status')),
    sa.CheckConstraint('sensitivity_level BETWEEN 0 AND 4', name=op.f('ck_table_columns_sensitivity_level')),
    sa.ForeignKeyConstraint(['sensitivity_code'], ['sdms.sensitivity_types.code'], name=op.f('fk_table_columns_sensitivity_code_sensitivity_types'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['table_id'], ['sdms.registered_tables.id'], name=op.f('fk_table_columns_table_id_registered_tables'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_table_columns')),
    sa.UniqueConstraint('table_id', 'column_name', name='uq_table_columns_table_id_column_name'),
    sa.UniqueConstraint('table_id', 'ordinal_position', name='uq_table_columns_table_id_ordinal_position'),
    schema='sdms'
    )
    op.create_table('column_policies',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('table_id', sa.BigInteger(), nullable=False),
    sa.Column('column_id', sa.BigInteger(), nullable=False),
    sa.Column('role_id', sa.BigInteger(), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('access_mode', sa.String(length=16), nullable=False),
    sa.Column('mask_function', sa.String(length=32), nullable=True),
    sa.Column('mask_params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("access_mode IN ('ORIGINAL', 'MASK', 'HIDE')", name=op.f('ck_column_policies_access_mode')),
    sa.CheckConstraint('(role_id IS NOT NULL AND user_id IS NULL) OR (role_id IS NULL AND user_id IS NOT NULL)', name=op.f('ck_column_policies_scope')),
    sa.ForeignKeyConstraint(['column_id'], ['sdms.table_columns.id'], name=op.f('fk_column_policies_column_id_table_columns'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['role_id'], ['sdms.data_roles.id'], name=op.f('fk_column_policies_role_id_data_roles'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['table_id'], ['sdms.registered_tables.id'], name=op.f('fk_column_policies_table_id_registered_tables'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['sdms.users.id'], name=op.f('fk_column_policies_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_column_policies')),
    schema='sdms'
    )
    op.create_table('row_policies',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('table_id', sa.BigInteger(), nullable=False),
    sa.Column('column_id', sa.BigInteger(), nullable=True),
    sa.Column('role_id', sa.BigInteger(), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('operator', sa.String(length=16), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.CheckConstraint("operator IN ('ALL', 'EQ', 'NE', 'LT', 'LE', 'GT', 'GE', 'IN', 'IS_NULL', 'IS_NOT_NULL', 'CURRENT_USER')", name=op.f('ck_row_policies_operator')),
    sa.CheckConstraint('(role_id IS NOT NULL AND user_id IS NULL) OR (role_id IS NULL AND user_id IS NOT NULL)', name=op.f('ck_row_policies_scope')),
    sa.ForeignKeyConstraint(['column_id'], ['sdms.table_columns.id'], name=op.f('fk_row_policies_column_id_table_columns'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['role_id'], ['sdms.data_roles.id'], name=op.f('fk_row_policies_role_id_data_roles'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['table_id'], ['sdms.registered_tables.id'], name=op.f('fk_row_policies_table_id_registered_tables'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['sdms.users.id'], name=op.f('fk_row_policies_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_row_policies')),
    schema='sdms'
    )
    op.create_table('scan_findings',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('scan_id', sa.BigInteger(), nullable=False),
    sa.Column('column_id', sa.BigInteger(), nullable=False),
    sa.Column('detector_code', sa.String(length=64), nullable=False),
    sa.Column('sensitivity_code', sa.String(length=32), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('match_ratio', sa.Float(), nullable=False),
    sa.Column('matched_rows', sa.Integer(), nullable=False),
    sa.Column('sample_rows', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('row_numbers', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['column_id'], ['sdms.table_columns.id'], name=op.f('fk_scan_findings_column_id_table_columns'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['scan_id'], ['sdms.discovery_scans.id'], name=op.f('fk_scan_findings_scan_id_discovery_scans'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['sensitivity_code'], ['sdms.sensitivity_types.code'], name=op.f('fk_scan_findings_sensitivity_code_sensitivity_types')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scan_findings')),
    schema='sdms'
    )
    sensitivity_types = sa.table(
        "sensitivity_types",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.String),
        sa.column("default_level", sa.Integer),
        sa.column("default_mask_function", sa.String),
        sa.column("default_mask_params", postgresql.JSONB),
        schema="sdms",
    )
    op.bulk_insert(
        sensitivity_types,
        [
            {"code": "PII", "name": "Персональные данные", "description": "Идентификаторы и контактные данные физических лиц", "default_level": 3, "default_mask_function": "FULL", "default_mask_params": {}},
            {"code": "PHI", "name": "Медицинские данные", "description": "Диагнозы, обследования и сведения о здоровье", "default_level": 4, "default_mask_function": "FULL", "default_mask_params": {}},
            {"code": "FIN", "name": "Финансовые данные", "description": "Платёжные реквизиты и финансовые операции", "default_level": 4, "default_mask_function": "FULL", "default_mask_params": {}},
            {"code": "AUTH", "name": "Аутентификационные данные", "description": "Пароли, ключи и токены доступа", "default_level": 4, "default_mask_function": "FULL", "default_mask_params": {}},
            {"code": "COMMERCIAL", "name": "Коммерческая тайна", "description": "Сведения с ограниченным коммерческим доступом", "default_level": 3, "default_mask_function": "FULL", "default_mask_params": {}},
        ],
    )


def downgrade() -> None:
    op.drop_table('scan_findings', schema='sdms')
    op.drop_table('row_policies', schema='sdms')
    op.drop_table('column_policies', schema='sdms')
    op.drop_table('table_columns', schema='sdms')
    op.drop_table('table_access', schema='sdms')
    op.drop_table('discovery_scans', schema='sdms')
    op.drop_index('ix_audit_events_user_id', table_name='audit_events', schema='sdms')
    op.drop_index('ix_audit_events_table_id', table_name='audit_events', schema='sdms')
    op.drop_index('ix_audit_events_occurred_at', table_name='audit_events', schema='sdms')
    op.drop_table('audit_events', schema='sdms')
    op.drop_table('session_tokens', schema='sdms')
    op.drop_table('registered_tables', schema='sdms')
    op.drop_table('users', schema='sdms')
    op.drop_table('sensitivity_types', schema='sdms')
    op.drop_table('data_roles', schema='sdms')
    op.execute("DROP SCHEMA IF EXISTS sdms CASCADE")
