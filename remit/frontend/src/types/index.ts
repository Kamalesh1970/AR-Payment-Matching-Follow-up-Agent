export type TxnStatus = 'unmatched' | 'suggested' | 'approved' | 'rejected' | 'unapplied'
export type InvoiceStatus = 'open' | 'partial' | 'paid' | 'disputed'
export type RoutingBand = 'HIGH' | 'REVIEW' | 'UNCLEAR'
export type VarianceType = 'EXACT' | 'SHORT' | 'EXCESS'
export type FollowupStage = 'gentle' | 'firm' | 'escalate'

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
  variance_paise: number
  variance_type: VarianceType
  variance_reason: string
  confidence: number
  routing: RoutingBand
  reasons: ReasonSignal[]
  status: 'pending' | 'approved' | 'rejected' | 'stale'
  was_overridden: boolean
}

export interface BankTxn {
  id: number
  external_ref: string | null
  amount_paise: number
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

