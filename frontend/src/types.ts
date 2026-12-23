export interface User {
  id: number;
  username: string;
  full_name: string;
  system_role: 'ADMIN' | 'USER';
  data_role_id: number | null;
  data_role_name: string | null;
  is_active: boolean;
}

export interface AuthResponse {
  user: User;
  csrf_token: string;
}

export interface DataRole {
  id: number;
  name: string;
  description: string;
}

export interface RegisteredTable {
  id: number;
  schema_name: string;
  table_name: string;
  display_name: string;
  status: 'REGISTERED' | 'SCANNING' | 'SCANNED' | 'CONFIGURED' | 'PUBLISHED' | 'ERROR' | 'DELETED';
  view_schema: string;
  view_name: string;
  published_at: string | null;
  last_error: string | null;
}

export interface TableColumn {
  id: number;
  table_id: number;
  ordinal_position: number;
  column_name: string;
  data_type: string;
  is_nullable: boolean;
  is_primary_key: boolean;
  classification_status: 'UNREVIEWED' | 'CONFIRMED' | 'NOT_SENSITIVE';
  sensitivity_code: string | null;
  sensitivity_level: number;
  detection_confidence: number;
  detection_reason: string;
  match_ratio: number;
  is_active: boolean;
}

export interface TableSummary {
  table: RegisteredTable;
  total_columns: number;
  reviewed_columns: number;
  sensitive_columns: number;
}

export interface TableDetail {
  table: RegisteredTable;
  columns: TableColumn[];
  latest_scan_id: number | null;
}

export interface SourceTable {
  schema_name: string;
  table_name: string;
  registered: boolean;
}

export interface SensitivityType {
  code: string;
  name: string;
  description: string;
  default_level: number;
  default_mask_function: string;
  default_mask_params: Record<string, unknown>;
}

export interface TableAccess {
  id?: number;
  table_id?: number;
  role_id: number | null;
  user_id: number | null;
  allowed: boolean;
}

export interface ColumnPolicy {
  id?: number;
  table_id?: number;
  column_id: number;
  role_id: number | null;
  user_id: number | null;
  access_mode: 'ORIGINAL' | 'MASK' | 'HIDE';
  mask_function: string | null;
  mask_params: Record<string, unknown>;
}

export interface RowPolicy {
  id?: number;
  table_id?: number;
  column_id: number | null;
  role_id: number | null;
  user_id: number | null;
  operator: string;
  value: unknown;
}

export interface TablePolicies {
  table_access: TableAccess[];
  column_policies: ColumnPolicy[];
  row_policies: RowPolicy[];
}

export interface RowsResponse {
  items: Array<Record<string, unknown>>;
  total: number;
  page: number;
  page_size: number;
}

export interface ConnectionResponse {
  configured: true;
  name: string;
  host: string;
  port: number;
  database_name: string;
  admin_username: string;
  runtime_username: string;
  sslmode: string;
  status: string;
  last_error: string | null;
}

export interface AuditEvent {
  id: number;
  occurred_at: string;
  archived_at: string | null;
  user_id: number | null;
  username: string;
  action: string;
  outcome: string;
  table_id: number | null;
  table_name: string | null;
  object_type: string | null;
  object_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  request_id: string;
}

export interface AuditResponse {
  items: AuditEvent[];
  total: number;
  page: number;
  page_size: number;
}
