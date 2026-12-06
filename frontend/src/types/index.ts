export type UserRole = 'VIEWER' | 'ANALYST' | 'APPROVER' | 'ADMIN'
export type TxnStatus = 'unmatched' | 'suggested' | 'approved' | 'rejected' | 'unapplied'
export type InvoiceStatus = 'open' | 'partial' | 'paid' | 'disputed' | 'cancelled'
export type RoutingBand = 'HIGH' | 'REVIEW' | 'UNCLEAR'
export type VarianceType = 'EXACT' | 'SHORT' | 'EXCESS'
export type FollowupStage = 'gentle' | 'firm' | 'escalate'

export interface User {
  id: number
  email: string
  role: UserRole
  is_active: boolean
}

export interface AuthResponse {
  access_token: string
  refresh_token: string
  token_type: string
  user: User
}

export interface ReasonSignal {
  signal: string
  value: number
  contribution: number
  detail: string
}

export interface Invoice {
  id: number
  invoice_no: string
  customer_id: number
  customer_name: string
  amount_paise: number
  paid_paise: number
  outstanding_paise: number
  currency: string
  issue_date: string
  due_date: string
  status: InvoiceStatus
  disputed_reason: string | null
  promise_to_pay_date: string | null
  days_overdue: number
}

export interface Suggestion {
  id: number
  txn_id: number
  invoice_ids: number[]
  invoices: Invoice[]
  matched_total_paise: number
  payment_currency: string
  fx_rate_used: string | null
  fx_rate_date: string | null
  fx_source: string | null
  variance_paise: number
  variance_type: VarianceType
  variance_reason: string
  confidence: number
  rule_confidence: number | null
  learned_confidence: number | null
  drift_detected: boolean
  routing: RoutingBand
  reasons: ReasonSignal[]
  status: 'pending' | 'approved' | 'rejected' | 'stale'
  was_overridden: boolean
}

export interface BankTxn {
  id: number
  external_ref: string | null
  amount_paise: number
  currency: string
  payer_name: string
  payer_account: string | null
  note: string
  txn_date: string
  status: TxnStatus
  best_suggestion: Suggestion | null
  suggestions: Suggestion[]
}

export interface PaginatedTransactions {
  items: BankTxn[]
  total: number
  page: number
  page_size: number
}

export interface OverdueInvoiceItem {
  id: number
  invoice_no: string
  outstanding_paise: number
  due_date: string
  days_overdue: number
  stage: FollowupStage
  status: InvoiceStatus
  suppressed_until: string | null
  has_stale_draft: boolean
}

export interface OverdueGroup {
  customer_id: number
  customer_name: string
  customer_email: string | null
  total_overdue_paise: number
  invoices: OverdueInvoiceItem[]
}

export interface FollowupDraftResponse {
  draft_id: number
  invoice_id: number
  invoice_no: string
  customer_name: string
  customer_email: string | null
  missing_email_warning: boolean
  stage: FollowupStage
  days_overdue: number
  subject: string
  body: string
  draft_only: boolean
  stale: boolean
}

export interface AuditEventItem {
  id: number
  actor: string
  action: string
  entity_type: string
  entity_id: string
  before: Record<string, unknown>
  after: Record<string, unknown>
  created_at: string
}

export interface PaginatedAudit {
  items: AuditEventItem[]
  total: number
  page: number
  page_size: number
}

export interface MetricsResponse {
  reporting_currency: string
  includes_converted_amounts: boolean
  open_receivables_paise: number
  overdue_paise: number
  unmatched_count: number
  total_txns: number
  auto_suggest_rate: number
  approval_rate: number
  override_rate: number
  avg_time_to_apply_sec: number
  ageing_buckets_paise: Record<'0-7' | '8-21' | '22+', number>
  confidence_distribution: Record<RoutingBand, number>
}

export interface ImportReport {
  inserted: number
  skipped?: number
  duplicates?: number
  errors: Array<{ row: number; error: string }>
}

export interface FxRateItem {
  id: number
  base_currency: string
  quote_currency: string
  rate: string
  as_of_date: string
  source: string
}

export interface FeedStatusItem {
  provider_id: string
  last_event_at: string
  processed: number
  failed: number
  dead_letter: number
  received: number
}

export interface FeedEventItem {
  id: number
  provider_id: string
  idempotency_key: string
  status: string
  retry_count: number
  error_message: string | null
  result_summary: Record<string, unknown>
  created_at: string
  processed_at: string | null
  payload?: Record<string, unknown>
}

export interface ErpStatusResponse {
  health: { connector: string; ok: boolean; inbox_exists?: boolean; outbox_dir?: string }
  sync_state: {
    cursor: string | null
    last_success_at: string | null
    last_error: string | null
    consecutive_failures: number
    circuit_open_until: string | null
  }
  outbox_counts: { pending: number; failed: number; acknowledged: number }
}

export interface ErpOutboxItem {
  id: number
  allocation_id: number
  txn_id: number
  invoice_id: number
  invoice_no: string
  connector: string
  idempotency_key: string
  status: string
  retry_count: number
  external_reference: string | null
  last_error: string | null
  created_at: string
}

export interface RankerModelItem {
  id: number
  version: string
  feature_version: string
  algorithm: string
  calibration_method: string
  is_active: boolean
  is_synthetic: boolean
  training_rows_count: number
  training_window: string
  metrics: {
    val_rows: number
    val_precision: number
    val_recall: number
    brier_score: number
    baseline_brier_score: number
    calibration_curve: Array<{ pred: number; true: number }>
  }
  created_at: string
}

export interface ModelsResponse {
  ml_mode: string
  feature_version: string
  models: RankerModelItem[]
}
