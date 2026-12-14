import axios from "axios";

export const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL ?? "/api",
  timeout: 20000
});

const transientStatusCodes = new Set([408, 429, 500, 502, 503, 504]);

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (!axios.isAxiosError(error)) {
      throw error;
    }

    const config = error.config;
    if (!config || config.method?.toLowerCase() !== "get") {
      throw error;
    }

    const retryCount = Number((config as { _retryCount?: number })._retryCount ?? 0);
    const status = error.response?.status;
    const isTransient = !error.response || (status !== undefined && transientStatusCodes.has(status));
    if (!isTransient || retryCount >= 3) {
      throw error;
    }

    (config as { _retryCount?: number })._retryCount = retryCount + 1;
    await new Promise((resolve) => globalThis.setTimeout(resolve, 800 * (retryCount + 1)));
    return api(config);
  }
);

api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("ipam-token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

export type Pool = {
  id: string;
  cidr: string;
  prefix: number;
  size: number;
  start: string;
  end: string;
  name: string;
  region: string;
  source: string;
  created_at: string;
  description: string;
  category: string;
  lifecycle_state: string;
  resource_status: string;
  operational_state: string;
  administrative_state: string;
  usage_state: string;
  resource_specification_id: string;
  resource_specification_name: string;
  resource_type: string;
  resource_role: string;
  address_family: string;
  ip_version: string;
  parent_resource_id: string;
  parent_cidr: string;
  allocation_policy: string;
  reservation_policy: string;
  vrf_name: string;
  route_distinguisher: string;
  route_target: string;
  vlan_id: string;
  asn: string;
  site_id: string;
  site_name: string;
  location_name: string;
  owner: string;
  cost_center: string;
  security_zone: string;
  provider: string;
  source_system: string;
  external_id: string;
  href: string;
  version: string;
  start_date: string;
  end_date: string;
  last_audit_at: string;
  tags: string;
};

export type Assignment = {
  id: string;
  cidr: string;
  prefix: number;
  size: number;
  start: string;
  end: string;
  first_usable: string;
  last_usable: string;
  assignment_status_id: number;
  service_provider_id: string;
  service_provider_name: string;
  action_flag: string;
  cst_sync_status: string;
  ripe_sync_status: string;
  assignment_target_type: AssignmentTargetType;
  assignment_name: string;
  assignment_description: string;
  resource_relationship_type: string;
  logical_resource_id: string;
  resource_specification_id: string;
  resource_specification_name: string;
  resource_type: string;
  resource_category: string;
  resource_role: string;
  resource_lifecycle_state: string;
  resource_usage_state: string;
  resource_operational_state: string;
  resource_administrative_state: string;
  service_specification_id: string;
  service_specification_name: string;
  service_specification_type: string;
  service_instance_id: string;
  service_id: string;
  service_instance_name: string;
  service_type: string;
  service_category: string;
  service_order_id: string;
  siebel_order_number: string;
  bss_customer_id: string;
  siebel_last_sync_at: string;
  siebel_last_checked_at: string;
  siebel_payload_hash: string;
  siebel_payload_json: string;
  service_characteristics: string;
  product_specification_id: string;
  product_specification_name: string;
  product_class: string;
  product_offering_id: string;
  product_offering_name: string;
  product_instance_id: string;
  customer_id: string;
  customer_name: string;
  customer_type: string;
  subnet_type: string;
  organization_name: string;
  organization_id: string;
  customer_type_id: string;
  region_id: string;
  city_id: string;
  full_name: string;
  mobile_number: string;
  id_number: string;
  email: string;
  customer_account_id: string;
  customer_segment: string;
  commercial_reg_id: string;
  unified_number: string;
  contact_number: string;
  contact_email: string;
  city: string;
  region: string;
  contact_name: string;
  internal_consumer_type: string;
  internal_business_unit: string;
  internal_application_id: string;
  internal_application_name: string;
  internal_environment: string;
  internal_owner_team: string;
  internal_cost_center: string;
  internal_project_code: string;
  internal_change_request_id: string;
  internal_justification: string;
  l3_service: string;
  service: string;
  owner: string;
  site: string;
  site_id: string;
  location_name: string;
  latitude: string;
  longitude: string;
  vrf_name: string;
  vlan_id: string;
  asn: string;
  routing_domain: string;
  route_distinguisher: string;
  route_target: string;
  network_slice: string;
  security_zone: string;
  gateway_ip: string;
  dns_profile: string;
  dhcp_scope: string;
  nat_policy: string;
  qos_profile: string;
  access_technology_id: string;
  access_technology: string;
  service_description: string;
  requested_by: string;
  approved_by: string;
  approval_reference: string;
  reserved_until: string;
  assignment_purpose: string;
  environment: string;
  status: AssignmentStatus;
  assignment_date: string;
  notes: string;
  created_at: string;
};

export type AssignmentPage = {
  items: Assignment[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  search: string;
};

export type AssignmentPageParams = {
  page?: number;
  page_size?: number;
  search?: string;
};

export type AssignmentStatus = "Reserved" | "Active" | "Planned" | "Retiring" | "Quarantined" | "Blocked";
export type AssignmentTargetType = "business_customer" | "internal" | "individual";

export type User = {
  id: string;
  username: string;
  role: "admin" | "operator" | "viewer";
  status: "Active" | "Disabled";
  created_at: string;
};

export type AuditEvent = {
  id: string;
  user: string;
  timestamp: string;
  action: string;
  entity_type: string;
  entity_id: string;
  old_value: string;
  new_value: string;
};

export type DashboardSummary = {
  total_pools: number;
  total_ips: number;
  assigned_ips: number;
  assignment_records: number;
  ripe_pending: number;
  cst_pending: number;
  salam_total_pools: number;
  salam_total_ips: number;
  salam_assigned_ips: number;
  salam_assignment_records: number;
  salam_ripe_pending: number;
  salam_cst_pending: number;
  generated_at: string;
};

export type Conflict = {
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  ranges: string[];
  assignment_ids?: string[];
  resource_uuids?: string[];
  resolution_status?: string;
};

export type ConflictAutoResolveResult = {
  resolved_groups: number;
  accepted_assignments: number;
  rejected_assignments: number;
  skipped_groups: number;
  message: string;
};

export type BulkResult = {
  imported: number;
  blocked: number;
  errors: string[];
  output_rows?: BulkOutputRow[];
};

export type BulkBatch = {
  id: string;
  operation_type: "POOL_IMPORT" | "ASSIGNMENT_IMPORT" | string;
  status: "RUNNING" | "COMPLETED" | "COMPLETED_WITH_ERRORS" | "FAILED" | string;
  file_name: string;
  total_rows: number;
  success_count: number;
  failure_count: number;
  imported_count: number;
  blocked_count: number;
  started_at: string;
  completed_at: string;
  duration_ms: number;
  error_summary: string;
  result_json: string;
  created_by: string;
  parent_batch_id?: string;
  resubmittable_rows?: number;
};

// Stop a running bulk batch: it ends before its next row; rows not processed can be resubmitted.
export async function stopBulkBatch(batchId: string) {
  const { data } = await api.post<BulkBatch>(`/bulk/batches/${batchId}/stop`);
  return data;
}

export async function resubmitFailedBulkRows(batchId: string) {
  const { data } = await api.post<BulkBatch>(`/bulk/batches/${batchId}/resubmit-failed`);
  return data;
}

export type RipeConfig = {
  base_url: string;
  auth_type: string;
  username: string;
  password_configured: boolean;
  connection_timeout: number;
  read_timeout: number;
  default_maintainer: string;
  updated_at: string;
};

export type RipeConfigPayload = {
  base_url: string;
  auth_type: string;
  username: string;
  password?: string;
  connection_timeout: number;
  read_timeout: number;
  default_maintainer: string;
};

export type SiebelConfig = {
  username: string;
  dsn: string;
  password_configured: boolean;
  connection_timeout: number;
  query_sql: string;
  updated_at: string;
};

export type SiebelConfigPayload = {
  username: string;
  password?: string;
  dsn: string;
  connection_timeout: number;
  query_sql: string;
};

export type SiebelConnectionTestResponse = {
  success: boolean;
  message: string;
  dsn: string;
  tested_at: string;
};
export type SiebelLookupMatch = {
  service_id: string;
  order_number: string;
  assignment: Partial<AssignmentPayload>;
  raw: Record<string, string>;
};
export type SiebelLookupResponse = {
  service_id: string;
  order_number: string;
  found: boolean;
  assignment: Partial<AssignmentPayload>;
  raw: Record<string, string>;
  matches?: SiebelLookupMatch[];
  truncated?: boolean;
  message: string;
};

export type BssSyncAuditRecord = {
  id: string;
  assignment_id: string;
  service_id: string;
  siebel_order_number: string;
  changed_field: string;
  old_value: string;
  new_value: string;
  synced_at: string;
  status: string;
};

export type BssDeltaSyncResponse = {
  checked: number;
  updated: number;
  unchanged: number;
  ambiguous?: number;
  failed: number;
  audit: BssSyncAuditRecord[];
  message: string;
};

export type RipeAllocatedPool = {
  id: string;
  pool_name: string;
  cidr: string;
  start_ip: string;
  end_ip: string;
  allocation_type: string;
  source: string;
  created_date: string;
  created_at: string;
};

export type RipeAllocatedPoolBulkResult = {
  imported: number;
  blocked: number;
  errors: string[];
  pools: RipeAllocatedPool[];
};

export type RipeReportResponse = {
  pool: RipeAllocatedPool | null;
  report_type: string;
  date_from: string;
  date_to: string;
  maintainer: string;
  rows: Array<Record<string, string | number>>;
  message: string;
};

export type RipeDiscoveredRootPool = {
  pool_name: string;
  allocation_range: string;
  cidr: string;
  total_ips: number;
  start_ip: string;
  end_ip: string;
  ripe_maintainer: string;
  ripe_status: string;
  source: string;
  local_sync_status: string;
  cst_sync_status: string;
  last_sync_date: string;
  object_href: string;
};

export type RipeAllocationDiscrepancy = {
  id: string;
  pool_cidr: string;
  pool_uuid: string;
  case_type: "WHOLE_POOL" | "SUBNETTED" | "FULLY_SOLD" | string;
  status: "PENDING_CONFIRMATION" | "READY" | "BLOCKED" | "APPLYING" | "APPLIED" | "RESOLVED" | string;
  kept: string[];
  sold: string[];
  cst_records: Array<{ cidr: string; transactionId: string; part: string; cstStatus: string }>;
  plan: Array<{ operation: string; cidr: string; transactionId: string; reason: string }>;
  blockers: string[];
  seen_count: number;
  first_seen_at: string;
  last_seen_at: string;
  confirmed_at: string;
  applied_at: string;
  batch_id: string;
  message: string;
};

export type RipeDiscoveryResponse = {
  maintainer: string;
  rows: RipeDiscoveredRootPool[];
  message: string;
  discrepancies?: RipeAllocationDiscrepancy[];
};

export async function getRipeAllocationDiscrepancies() {
  const { data } = await api.get<RipeAllocationDiscrepancy[]>("/ripe/allocation-discrepancies");
  return data;
}

export async function confirmRipeAllocationDiscrepancy(id: string) {
  const { data } = await api.post<RipeAllocationDiscrepancy>(`/ripe/allocation-discrepancies/${id}/confirm`);
  return data;
}

export async function applyRipeAllocationDiscrepancy(id: string) {
  const { data } = await api.post<RipeAllocationDiscrepancy>(`/ripe/allocation-discrepancies/${id}/apply`, null, { timeout: 10 * 60 * 1000 });
  return data;
}

export type RipePushResponse = {
  success: boolean;
  status_code: number;
  assignment_id: string;
  cidr: string;
  ripe_sync_status: string;
  message: string;
  request_object: Record<string, unknown>;
  response_body: string;
};

export type CstConfig = {
  id: string;
  enabled: boolean;
  service_provider_id: string;
  auto_execute: boolean;
  scheduled_sync_enabled: boolean;
  send_enabled: boolean;
  update_enabled: boolean;
  delete_enabled: boolean;
  get_enabled: boolean;
  resource_scope: CstResourceScope;
  integration_mode: "Real API";
  host: string;
  port: number;
  base_url: string;
  token_path: string;
  send_path: string;
  update_path: string;
  delete_path: string;
  get_path: string;
  auth_username: string;
  accept_language: "EN" | "AR" | string;
  auth_password_configured: boolean;
  api_access_key_configured: boolean;
  user_key_configured: boolean;
  verify_ssl: boolean;
  connection_timeout: number;
  read_timeout: number;
  token_refresh_buffer_seconds: number;
  token_expires_at: string;
  token_cached: boolean;
  schedule_time: string;
  schedule_timezone: string;
  last_scheduled_run_date: string;
  last_scheduled_run_at: string;
  batch_size_limit: number;
  send_payload_batch_size: number;
  hourly_request_limit: number;
  updated_at: string;
};

export type CstConfigPayload = Partial<Pick<CstConfig, "enabled" | "service_provider_id" | "auto_execute" | "scheduled_sync_enabled" | "send_enabled" | "update_enabled" | "delete_enabled" | "get_enabled" | "resource_scope" | "integration_mode" | "host" | "port" | "base_url" | "token_path" | "send_path" | "update_path" | "delete_path" | "get_path" | "auth_username" | "accept_language" | "verify_ssl" | "connection_timeout" | "read_timeout" | "token_refresh_buffer_seconds" | "schedule_time" | "schedule_timezone" | "batch_size_limit" | "send_payload_batch_size" | "hourly_request_limit">> & {
  auth_password?: string;
  api_access_key?: string;
  user_key?: string;
};

export type CstConnectionTestResponse = {
  success: boolean;
  message: string;
  token_path: string;
  token_expires_at: string;
  tested_at: string;
};

export type DatabaseConnectionStatus = {
  current_engine: string;
  sqlite_path: string;
  database_url_configured: boolean;
  database_url_redacted: string;
  postgres_driver_available: boolean;
  postgres_runtime_supported: boolean;
  message: string;
};

export type DatabaseConnectionPayload = {
  host: string;
  port: number;
  database: string;
  username: string;
  password?: string;
  ssl_mode: string;
  connect_timeout: number;
};

export type DatabaseConnectionTestResponse = {
  success: boolean;
  message: string;
  server_version: string;
  database: string;
  username: string;
  tested_at: string;
};
export type CstSyncSummary = {
  enabled: boolean;
  auto_execute: boolean;
  scheduled_sync_enabled: boolean;
  schedule_time: string;
  schedule_timezone: string;
  last_scheduled_run_date: string;
  last_scheduled_run_at: string;
  total_jobs: number;
  pending_jobs: number;
  running_jobs: number;
  success_jobs: number;
  failed_jobs: number;
  blocked_jobs: number;
  total_transactions: number;
  last_batch_at: string;
};

export type CstSyncBatch = {
  id: string;
  workflow_type: string;
  status: string;
  total_jobs: number;
  completed_jobs: number;
  failed_jobs: number;
  blocked_jobs: number;
  created_at: string;
  completed_at: string;
};

export type CstSyncJob = {
  id: string;
  batch_id: string;
  resource_uuid: string;
  transaction_id: string;
  operation: string;
  sequence_no: number;
  depends_on_job_id: string;
  cidr: string;
  service_provider_id: string;
  payload_json: string;
  response_json: string;
  status: string;
  attempt_count: number;
  last_error: string;
  created_at: string;
  updated_at: string;
};


export type CstResourceScope = "all" | "assigned" | "unassigned";

export type CstManualMigrationRequest = {
  limit?: number;
  execute_immediately?: boolean;
  force_api_override?: boolean;
  include_existing_transactions?: boolean;
  only_cst_ready?: boolean;
  resource_scope?: CstResourceScope;
};

export type CstMigrationReviewRequest = {
  page?: number;
  page_size?: number;
  search?: string;
  assignment_status?: string;
  transaction_type?: string;
  validation_status?: string;
  created_from?: string;
  created_to?: string;
  resource_scope?: CstResourceScope;
  include_existing_transactions?: boolean;
};

export type CstMigrationReviewItem = {
  review_id: string;
  resource_uuid: string;
  operation: string;
  cidr: string;
  start_ip: string;
  end_ip: string;
  customer_name: string;
  customer_id: string;
  service_id: string;
  transaction_id: string;
  assignment_status_id: number;
  assignment_status: string;
  validation_status: string;
  validation_errors: string[];
  cst_sync_status: string;
  source_entity_type: string;
  created_at: string;
  eligible: boolean;
  reason: string;
  partial_reassignment?: string;
  composite_type?: string;
  steps?: string[];
};

export type CstMigrationReviewCounts = {
  total_matching: number;
  included_default: number;
  excluded: number;
  selected: number;
  valid: number;
  invalid: number;
};

export type CstMigrationReviewResponse = {
  page: number;
  page_size: number;
  total: number;
  resource_scope: CstResourceScope;
  generated_at: string;
  items: CstMigrationReviewItem[];
  all_matching_review_ids: string[];
  counts: CstMigrationReviewCounts;
};

export type CstMigrationReviewCreateRequest = {
  included_review_ids: string[];
  excluded_review_ids?: string[];
  resource_scope?: CstResourceScope;
  final_confirmed: boolean;
  created_by?: string;
};

export type CstMigrationReviewRejectedItem = {
  review_id: string;
  resource_uuid: string;
  cidr: string;
  operation: string;
  reason: string;
};

export type CstMigrationReviewCreateResult = {
  batch_id: string;
  created_jobs: number;
  included_transactions: number;
  rejected_count: number;
  skipped_count: number;
  created_at: string;
  created_by: string;
  message: string;
  rejected: CstMigrationReviewRejectedItem[];
  jobs: CstSyncJob[];
  partial_reassignments?: CstPartialReassignmentGroup[];
};
export type CstMigrationJobStats = {
  batch_id: string;
  workflow_type: string;
  status: string;
  total_jobs: number;
  pending_jobs: number;
  running_jobs: number;
  success_jobs: number;
  failed_jobs: number;
  blocked_jobs: number;
  not_required_jobs: number;
  external_api_calls: number;
  total_transactions: number;
  created_at: string;
  completed_at: string;
  last_error: string;
};

export type CstPartialReassignmentGroup = {
  container_cidr: string;
  container_transaction_id: string;
  container_assignment_status_id: number | null;
  status: "PLANNED" | "BLOCKED" | "CREATED";
  reason: string;
  operations: string[];
  batch_id: string;
  job_statuses: string[];
};

export type CstManualMigrationResult = {
  batch_id: string;
  created_jobs: number;
  processed_jobs: number;
  eligible_resources: number;
  skipped_resources: number;
  message: string;
  stats: CstMigrationJobStats | null;
  jobs: CstSyncJob[];
};
export type CstPendingPushResult = {
  started_at: string;
  completed_at: string;
  requested_jobs: number;
  processed_jobs: number;
  success_jobs: number;
  failed_jobs: number;
  pending_jobs: number;
  not_required_jobs: number;
  message: string;
  effective_limit: number;
  batch_size_limit: number;
  send_payload_batch_size: number;
  hourly_request_limit: number;
  rate_delay_seconds: number;
  force_api_override: boolean;
  resource_scope: CstResourceScope;
  jobs: CstSyncJob[];
};
export type CstSchedulerRun = {
  id: string;
  target_date: string;
  scheduled_for: string;
  status: string;
  batch_id: string;
  total_jobs: number;
  message: string;
  triggered_by: string;
  started_at: string;
  completed_at: string;
};

export type CstTransactionLedger = {
  transaction_id: string;
  cidr: string;
  resource_uuid: string;
  service_provider_id: string;
  first_used_at: string;
  last_status: string;
  retired_at: string;
  retired_reason: string;
  batch_id: string;
  correlation_id: string;
};
export type BulkOutputRow = {
  inputRowNumber: number;
  processingStatus: "SUCCESS" | "FAILED" | "PARTIAL_SUCCESS" | "IMPORTED_NOT_READY";
  processingMessage: string;
  generatedResourceUuid: string;
  generatedVersionUuid: string;
  generatedCidr: string;
  generatedSize: number;
  status: string;
  assignmentDate: string;
  customerName: string;
  assignmentType: string;
  cstSyncReady: boolean;
  cstValidationStatus: string;
  cstValidationErrors: string;
  cstValidationWarnings: string;
};

export type ResourceRecord = {
  resource_uuid: string;
  version_uuid: string;
  parent_resource_uuid: string;
  parent_version_uuid: string;
  transaction_id: string;
  cidr: string;
  prefix: number;
  start_ip: string;
  end_ip: string;
  size: number;
  ip_version: number;
  ownership_type: "BUSINESS" | "INDIVIDUAL" | "INTERNAL" | "INFRASTRUCTURE" | "POOL";
  status: "ASSIGNED_TO_BUSINESS" | "RESERVED" | "AVAILABLE" | "RETIRED";
  cidr_role: string;
  service_provider_id: string;
  service_provider_name: string;
  asn: string;
  assignment_status_id: number;
  service_id: string;
  organization_name: string;
  organization_id: string;
  customer_type_id: string;
  region_id: string;
  city_id: string;
  city: string;
  region: string;
  full_name: string;
  mobile_number: string;
  id_number: string;
  email: string;
  customer_name: string;
  owner: string;
  maintainer: string;
  assignment_date: string;
  update_date: string;
  access_technology_id: string;
  access_technology: string;
  service_description: string;
  description: string;
  action_flag: string;
  cst_sync_status: string;
  ripe_sync_status: string;
  ip_type: "PUBLIC" | "PRIVATE";
  root_pool_uuid: string;
  source_entity_type: string;
  source_entity_id: string;
  created_at: string;
  updated_at: string;
  assignment: AssignmentDetailRecord | null;
};

export type AssignmentDetailRecord = {
  id: string;
  resource_uuid: string;
  version_uuid: string;
  assignment_type: string;
  assignment_status_id: number;
  assignment_date: string;
  service_id: string;
  customer_name: string;
  organization_name: string;
  organization_id: string;
  customer_type_id: string;
  region_id: string;
  city_id: string;
  full_name: string;
  mobile_number: string;
  id_number: string;
  email: string;
  commercial_reg_id: string;
  unified_number: string;
  contact_number: string;
  contact_email: string;
  city: string;
  region: string;
  contact_name: string;
  service_instance_id: string;
  service_instance_name: string;
  service_type: string;
  service_category: string;
  l3_service: string;
  service: string;
  access_technology_id: string;
  access_technology: string;
  service_description: string;
  owner: string;
  purpose: string;
  created_at: string;
  updated_at: string;
};

export type PartitionDirection = "start" | "end";

export type PartialReassignmentFragment = {
  id: string;
  operation_id: string;
  kind: string;
  cidr: string;
  cst_operation: string;
  transaction_id: string;
  resource_uuid: string;
  cst_job_id: string;
  status: string;
  last_error: string;
  created_at: string;
  updated_at: string;
};

export type PartialReassignmentResult = {
  id: string;
  original_assignment_id: string;
  original_cidr: string;
  requested_cidr: string;
  status: string;
  original_transaction_id: string;
  assigned_transaction_id: string;
  message: string;
  created_at: string;
  updated_at: string;
  completed_at: string;
  fragments: PartialReassignmentFragment[];
  jobs: CstSyncJob[];
};
export type PartitionResult = {
  allocated: Assignment;
  remaining: {
    start: string | null;
    end: string | null;
    size: number;
    label: string;
    resource_uuid: string | null;
  };
  message: string;
};

export type AssignmentPayload = {
  cidr: string;
  assignment_status_id: number;
  service_provider_id: string;
  service_provider_name: string;
  action_flag: string;
  cst_sync_status: string;
  ripe_sync_status: string;
  assignment_target_type: AssignmentTargetType;
  assignment_name: string;
  assignment_description: string;
  service_specification_id: string;
  service_specification_name: string;
  service_specification_type: string;
  service_instance_id: string;
  service_id: string;
  service_instance_name: string;
  service_type: string;
  service_category: string;
  service_order_id: string;
  siebel_order_number: string;
  bss_customer_id: string;
  siebel_last_sync_at: string;
  siebel_last_checked_at: string;
  siebel_payload_hash: string;
  siebel_payload_json: string;
  service_characteristics: string;
  product_specification_id: string;
  product_specification_name: string;
  product_class: string;
  product_offering_id: string;
  product_offering_name: string;
  product_instance_id: string;
  customer_id: string;
  customer_name: string;
  customer_type: string;
  subnet_type: string;
  organization_name: string;
  organization_id: string;
  customer_type_id: string;
  region_id: string;
  city_id: string;
  full_name: string;
  mobile_number: string;
  id_number: string;
  email: string;
  customer_account_id: string;
  customer_segment: string;
  commercial_reg_id: string;
  unified_number: string;
  contact_number: string;
  contact_email: string;
  city: string;
  region: string;
  contact_name: string;
  internal_consumer_type: string;
  internal_business_unit: string;
  internal_application_id: string;
  internal_application_name: string;
  internal_environment: string;
  internal_owner_team: string;
  internal_cost_center: string;
  internal_project_code: string;
  internal_change_request_id: string;
  internal_justification: string;
  l3_service: string;
  service: string;
  owner: string;
  site: string;
  site_id: string;
  location_name: string;
  vrf_name: string;
  vlan_id: string;
  asn: string;
  routing_domain: string;
  security_zone: string;
  gateway_ip: string;
  dns_profile: string;
  dhcp_scope: string;
  nat_policy: string;
  qos_profile: string;
  access_technology_id: string;
  access_technology: string;
  service_description: string;
  requested_by: string;
  approved_by: string;
  approval_reference: string;
  reserved_until: string;
  assignment_purpose: string;
  environment: string;
  status: AssignmentStatus;
  assignment_date: string;
  notes: string;
};

export async function login(username: string, password: string) {
  const { data } = await api.post<{ token: string; username: string; role: string }>("/auth/login", { username, password });
  return data;
}

export async function getPools() {
  const { data } = await api.get<Pool[]>("/pools");
  return data;
}

export async function getDashboardSummary() {
  const { data } = await api.get<DashboardSummary>("/dashboard/summary");
  return data;
}

export async function startPartialReassignment(assignmentId: string, payload: AssignmentPayload) {
  const { data } = await api.post<PartialReassignmentResult>(`/assignments/${assignmentId}/partial-reassign`, payload);
  return data;
}

export async function retryPartialReassignment(operationId: string) {
  const { data } = await api.post<PartialReassignmentResult>(`/assignments/partial-reassign/${operationId}/retry`);
  return data;
}
export async function getAssignments() {
  const { data } = await api.get<Assignment[]>("/assignments");
  return data;
}

export async function getRegistryCoverageAssignments() {
  const { data } = await api.get<Assignment[]>("/assignments", { timeout: 15 * 60 * 1000 });
  return data;
}


export async function getAssignmentsPage(params: AssignmentPageParams = {}) {
  const { data } = await api.get<AssignmentPage>("/assignments/page", { params });
  return data;
}
export async function getResources() {
  const { data } = await api.get<ResourceRecord[]>("/resources");
  return data;
}

export async function getUsers() {
  const { data } = await api.get<User[]>("/users");
  return data;
}

export async function getConflicts() {
  const { data } = await api.get<Conflict[]>("/conflicts");
  return data;
}

export async function acceptConflictAssignment(assignmentId: string) {
  const { data } = await api.post<Assignment>(`/conflicts/assignments/${assignmentId}/accept`);
  return data;
}

export async function rejectConflictAssignment(assignmentId: string) {
  const { data } = await api.post<Assignment>(`/conflicts/assignments/${assignmentId}/reject`);
  return data;
}

export async function autoResolveExactDuplicateConflicts() {
  const { data } = await api.post<ConflictAutoResolveResult>("/conflicts/auto-resolve/exact-duplicates");
  return data;
}

export type ResourceHistoryEvent = {
  id: string;
  timestamp: string;
  user: string;
  action: string;
  label: string;
  cidr: string;
  customer: string;
  service_id: string;
  status: string;
  detail: string;
};

// Lifecycle history of one subnet (assign, release, partial reassignment, edits...) from the full audit log.
export async function getResourceHistory(cidr: string, entityId: string) {
  const { data } = await api.get<ResourceHistoryEvent[]>("/resources/history", { params: { cidr, entity_id: entityId } });
  return data;
}

export type ChangeTotals = {
  assigned: number;
  assigned_ips: number;
  released: number;
  released_ips: number;
  partial_reassignments: number;
  edited: number;
  cst_succeeded: number;
  cst_failed: number;
};

export type DashboardChanges = {
  period_from: string;
  period_to: string;
  previous_from: string;
  previous_to: string;
  current: ChangeTotals;
  previous: ChangeTotals;
  days: Array<{ date: string; assigned: number; assigned_ips: number; released: number; released_ips: number; edited: number }>;
};

// Changes in a period of local days compared with the period of equal length before it.
export async function getDashboardChanges(dateFrom: string, dateTo: string) {
  const tzOffsetMinutes = -new Date().getTimezoneOffset();
  const { data } = await api.get<DashboardChanges>("/dashboard/changes", { params: { date_from: dateFrom, date_to: dateTo, tz_offset_minutes: tzOffsetMinutes } });
  return data;
}

export type RipeReconciliationRun = {
  id: string;
  status: "RUNNING" | "COMPLETED" | "FAILED" | string;
  started_at: string;
  completed_at: string;
  ripe_rows: number;
  lir_rows: number;
  summary: Record<string, number>;
  message: string;
};

export type RipeReconciliationRow = {
  category: string;
  cidr: string;
  ripe_inetnum: string;
  ripe_netname: string;
  ripe_descr: string;
  ripe_status: string;
  ripe_last_modified: string;
  local_cidr: string;
  local_assignment_id: string;
  local_customer: string;
  local_target: string;
  confidence: number;
  matched_names: string;
  note: string;
};

export async function startRipeReconciliation() {
  const { data } = await api.post<RipeReconciliationRun>("/ripe/reconciliation/runs");
  return data;
}

export async function getRipeReconciliationRuns() {
  const { data } = await api.get<RipeReconciliationRun[]>("/ripe/reconciliation/runs");
  return data;
}

export async function getRipeReconciliationRows(runId: string, params: { category?: string; search?: string; offset?: number; limit?: number }) {
  const { data } = await api.get<{ run: RipeReconciliationRun; total: number; rows: RipeReconciliationRow[] }>(`/ripe/reconciliation/runs/${runId}/rows`, { params });
  return data;
}

export async function getAuditEvents() {
  const { data } = await api.get<AuditEvent[]>("/audit");
  return data;
}

export async function getBulkBatches() {
  const { data } = await api.get<BulkBatch[]>("/bulk/batches");
  return data;
}

export async function getDatabaseConnectionStatus() {
  const { data } = await api.get<DatabaseConnectionStatus>("/database/status");
  return data;
}

export async function testDatabaseConnection(payload: DatabaseConnectionPayload) {
  const { data } = await api.post<DatabaseConnectionTestResponse>("/database/test-postgres", payload);
  return data;
}
export async function getRipeConfig() {
  const { data } = await api.get<RipeConfig>("/ripe/config");
  return data;
}

export async function getSiebelConfig() {
  const { data } = await api.get<SiebelConfig>("/siebel/config");
  return data;
}

export async function testSiebelConnection() {
  const { data } = await api.post<SiebelConnectionTestResponse>("/siebel/config/test-connection");
  return data;
}
export async function getRipeAllocatedPools() {
  const { data } = await api.get<RipeAllocatedPool[]>("/ripe/allocated-pools");
  return data;
}

export async function getCstConfig() {
  const { data } = await api.get<CstConfig>("/cst/config");
  return data;
}

export async function updateCstConfig(payload: CstConfigPayload) {
  const { data } = await api.put<CstConfig>("/cst/config", payload);
  return data;
}

export async function testCstConnection() {
  const { data } = await api.post<CstConnectionTestResponse>("/cst/config/test-token");
  return data;
}

export async function getCstSummary() {
  const { data } = await api.get<CstSyncSummary>("/cst/summary");
  return data;
}

export async function getCstBatches(params: { limit?: number; search?: string; status?: string } = {}) {
  const { data } = await api.get<CstSyncBatch[]>("/cst/batches", { params });
  return data;
}

export async function getCstSchedulerRuns() {
  const { data } = await api.get<CstSchedulerRun[]>("/cst/scheduler-runs");
  return data;
}

export async function runCstDayMinusOneSync(targetDate = "") {
  const { data } = await api.post<CstSchedulerRun>("/cst/schedule/run-day-minus-one", null, { params: targetDate ? { target_date: targetDate } : undefined });
  return data;
}

export async function getCstJobs() {
  const { data } = await api.get<CstSyncJob[]>("/cst/jobs");
  return data;
}

export type DeletedAssignmentRecord = {
  id: string;
  assignment_id: string;
  cidr: string;
  size: number;
  start_ip: string;
  end_ip: string;
  customer_name: string;
  customer_id: string;
  organization_id: string;
  service_id: string;
  assignment_type: string;
  assignment_status: string;
  assignment_date: string;
  event_type: string;
  source: string;
  reason: string;
  cst_action: string;
  cst_transaction_id: string;
  deleted_at: string;
  deleted_by: string;
  assignment_json: string;
  local_state: string;
  local_state_detail: string;
  cst_record_status: string;
};

export type DeletedAssignmentRestoreResult = {
  dry_run: boolean;
  restored: number;
  already_restored: number;
  not_restorable: Record<string, number>;
  pending_unassign: number;
  message: string;
};

export async function restoreDeletedAssignmentBlocks(dryRun: boolean) {
  const { data } = await api.post<DeletedAssignmentRestoreResult>("/reports/deleted-assignments/restore", null, { params: { dry_run: dryRun }, timeout: 10 * 60 * 1000 });
  return data;
}

export async function getDeletedAssignmentsReport() {
  const { data } = await api.get<DeletedAssignmentRecord[]>("/reports/deleted-assignments", { timeout: 5 * 60 * 1000 });
  return data;
}

export async function getCstBatchJobs(batchId: string, status = "all") {
  const { data } = await api.get<CstSyncJob[]>(`/cst/batches/${batchId}/jobs`, { params: { status } });
  return data;
}

export async function getCstTransactions() {
  const { data } = await api.get<CstTransactionLedger[]>("/cst/transactions");
  return data;
}

export async function reviewCstMigrationJobs(payload: CstMigrationReviewRequest = {}) {
  const { data } = await api.post<CstMigrationReviewResponse>("/cst/migration-jobs/review", payload, { timeout: 15 * 60 * 1000 });
  return data;
}

export async function createCstMigrationJobFromReview(payload: CstMigrationReviewCreateRequest) {
  const { data } = await api.post<CstMigrationReviewCreateResult>("/cst/migration-jobs/review/create", payload);
  return data;
}
export async function createManualCstMigrationJob(payload: CstManualMigrationRequest = {}) {
  const { data } = await api.post<CstManualMigrationResult>("/cst/migration-jobs/manual", payload);
  return data;
}

export async function getCstMigrationJobStats(batchId: string) {
  const { data } = await api.get<CstMigrationJobStats>(`/cst/migration-jobs/${batchId}/stats`);
  return data;
}

export async function listCstMigrationJobStats(limit = 50) {
  const { data } = await api.get<CstMigrationJobStats[]>("/cst/migration-jobs/stats", { params: { limit } });
  return data;
}
export async function bootstrapCurrentCstResources() {
  const { data } = await api.post<CstSyncJob[]>("/cst/bootstrap-current");
  return data;
}

export async function reconcileCstResources() {
  const { data } = await api.post<CstSyncJob[]>("/cst/reconcile");
  return data;
}


export type CstAppliedJobsCleanupResult = {
  dry_run: boolean;
  checked_jobs: number;
  already_applied_jobs: number;
  by_operation: Record<string, number>;
  removed_jobs: number;
  affected_batches: number;
  removed_empty_batches: number;
  samples: string[];
  message: string;
};

export async function removeAlreadyAppliedCstJobs(dryRun: boolean) {
  const { data } = await api.post<CstAppliedJobsCleanupResult>("/cst/jobs/remove-already-applied", null, { params: { dry_run: dryRun }, timeout: 10 * 60 * 1000 });
  return data;
}

export async function pushPendingCstJobs(limit = 0, resourceScope: CstResourceScope = "all") {
  const params = { ...(limit > 0 ? { limit } : {}), resource_scope: resourceScope };
  const { data } = await api.post<CstPendingPushResult>("/cst/jobs/push-pending", null, { params });
  return data;
}
export async function forcePushPendingCstJobs(limit = 0, resourceScope: CstResourceScope = "all") {
  const params = { ...(limit > 0 ? { limit } : {}), resource_scope: resourceScope };
  const { data } = await api.post<CstPendingPushResult>("/cst/jobs/push-pending/force", null, { params });
  return data;
}

export async function retryCstJob(jobId: string) {
  const { data } = await api.post<CstSyncJob>(`/cst/jobs/${jobId}/retry`);
  return data;
}

export type CstBatchDeleteResult = { batch_id: string; removed_jobs: number; kept_success_jobs: number; batch_removed: boolean; message: string };

export type AssignmentEditResult = {
  assignment: Assignment;
  changed_fields: string[];
  cst: string;
  ripe: string;
  message: string;
};

// Edit an assignment's data (never its subnet); CST and RIPE updates follow from the backend.
export async function editAssignment(assignmentId: string, changes: Record<string, string>, skipCstIfUnchanged = false, siebelRow?: Record<string, string>) {
  const { data } = await api.patch<AssignmentEditResult>(`/assignments/${assignmentId}`, { changes, skip_cst_if_unchanged: skipCstIfUnchanged, ...(siebelRow ? { siebel_row: siebelRow } : {}) });
  return data;
}

export async function deleteCstBatch(batchId: string) {
  const { data } = await api.delete<CstBatchDeleteResult>(`/cst/batches/${batchId}`);
  return data;
}

export async function retryFailedCstBatch(batchId: string) {
  const { data } = await api.post<CstSyncJob[]>(`/cst/batches/${batchId}/retry-failed`);
  return data;
}
