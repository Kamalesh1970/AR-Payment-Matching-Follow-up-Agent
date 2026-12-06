import type {
  FollowupDraftResponse,
  ImportReport,
  Invoice,
  MetricsResponse,
  OverdueGroup,
  PaginatedAudit,
  PaginatedTransactions,
  Suggestion,
} from '../types'

const BASE = '/api/v1'

export class ApiError extends Error {
  code: string
  status: number

  constructor(message: string, code = 'API_ERROR', status = 500) {
    super(message)
    this.code = code
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {}
  if (!(init?.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }
  const res = await fetch(`${BASE}${path}`, { ...init, headers: { ...headers, ...init?.headers } })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ message: `Request failed (${res.status})`, code: 'HTTP_ERROR' }))
    throw new ApiError(err.message || `Request failed (${res.status})`, err.code || 'HTTP_ERROR', res.status)
  }
  return res.json() as Promise<T>
}

export const api = {
  getTransactions: (status?: string, q?: string) => {
    const params = new URLSearchParams()
    if (status) params.set('status', status)
    if (q) params.set('q', q)
    params.set('page_size', '100')
    return request<PaginatedTransactions>(`/transactions?${params.toString()}`)
  },
  matchTxn: (txnId: number) => request<Suggestion[]>(`/transactions/${txnId}/match`, { method: 'POST' }),
  matchAll: () => request<{ processed: number; matched: number }>('/match-all', { method: 'POST' }),
  approveSuggestion: (
    suggestionId: number,
    payload?: { invoice_ids?: number[]; acknowledge_variance?: boolean }
  ) =>
    request<{ status: string; idempotent_replay: boolean }>(`/suggestions/${suggestionId}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload ?? {}),
    }),
  rejectSuggestion: (suggestionId: number) =>
    request<{ status: string }>(`/suggestions/${suggestionId}/reject`, { method: 'POST' }),
  getInvoices: () => request<Invoice[]>('/invoices'),
  getOverdue: () => request<OverdueGroup[]>('/followups/overdue'),
  draftFollowup: (invoiceId: number) =>
    request<FollowupDraftResponse>(`/followups/${invoiceId}/draft`, { method: 'POST' }),
  snoozeFollowup: (invoiceId: number, promiseToPayDate: string) =>
    request<{ invoice_id: number; promise_to_pay_date: string }>(`/followups/${invoiceId}/snooze`, {
      method: 'POST',
      body: JSON.stringify({ promise_to_pay_date: promiseToPayDate }),
    }),
  getAudit: (entity?: string) => {
    const params = new URLSearchParams({ page_size: '100' })
    if (entity) params.set('entity', entity)
    return request<PaginatedAudit>(`/audit?${params.toString()}`)
  },
  getMetrics: () => request<MetricsResponse>('/metrics'),
  importCsv: (kind: 'invoices' | 'bank-statement', file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<ImportReport>(`/imports/${kind}`, { method: 'POST', body: form })
  },
  resetDemo: () => request<{ status: string }>('/admin/reset-demo', { method: 'POST' }),
}

