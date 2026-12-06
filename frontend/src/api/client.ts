import type {
  AuthResponse,
  ErpOutboxItem,
  ErpStatusResponse,
  FeedEventItem,
  FeedStatusItem,
  FollowupDraftResponse,
  FxRateItem,
  ImportReport,
  Invoice,
  MetricsResponse,
  ModelsResponse,
  OverdueGroup,
  PaginatedAudit,
  PaginatedTransactions,
  Suggestion,
  User,
} from '../types'

import { API_BASE_URL } from '../lib/env'

const BASE = API_BASE_URL
const HEALTH_URL = BASE.replace(/\/api\/v1$/, '') + '/health'
const ACCESS_KEY = 'remit_access_token'
const REFRESH_KEY = 'remit_refresh_token'

let refreshPromise: Promise<string | null> | null = null
let onSessionExpired: (() => void) | null = null
let onApiUnreachable: (() => void) | null = null

export function setSessionExpiredHandler(cb: () => void) {
  onSessionExpired = cb
}

export function setApiUnreachableHandler(cb: () => void) {
  onApiUnreachable = cb
}

export async function pingHealth(): Promise<boolean> {
  try {
    const res = await fetch(HEALTH_URL)
    return res.ok
  } catch {
    return false
  }
}

export function getStoredTokens() {
  return {
    access: localStorage.getItem(ACCESS_KEY),
    refresh: localStorage.getItem(REFRESH_KEY),
  }
}

export function storeTokens(access: string, refresh: string) {
  localStorage.setItem(ACCESS_KEY, access)
  localStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

export class ApiError extends Error {
  code: string
  status: number

  constructor(message: string, code = 'API_ERROR', status = 500) {
    super(message)
    this.code = code
    this.status = status
  }
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise
  refreshPromise = (async () => {
    const { refresh } = getStoredTokens()
    if (!refresh) return null
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh }),
      })
      if (!res.ok) {
        clearTokens()
        onSessionExpired?.()
        return null
      }
      const data = (await res.json()) as AuthResponse
      storeTokens(data.access_token, data.refresh_token)
      return data.access_token
    } catch {
      clearTokens()
      onSessionExpired?.()
      return null
    } finally {
      refreshPromise = null
    }
  })()
  return refreshPromise
}

async function request<T>(path: string, init?: RequestInit, retry = true): Promise<T> {
  const headers: Record<string, string> = {}
  if (!(init?.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }
  const { access } = getStoredTokens()
  if (access) {
    headers['Authorization'] = `Bearer ${access}`
  }
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers: { ...headers, ...init?.headers } })
  } catch {
    onApiUnreachable?.()
    throw new ApiError('The server is starting up, this can take up to a minute', 'API_UNREACHABLE', 503)
  }
  if (res.status === 502 || res.status === 503 || res.status === 504) {
    onApiUnreachable?.()
    throw new ApiError('The server is starting up, this can take up to a minute', 'API_UNREACHABLE', res.status)
  }
  if (res.status === 401 && retry && !path.startsWith('/auth/')) {
    const newAccess = await refreshAccessToken()
    if (newAccess) {
      return request<T>(path, init, false)
    }
  }
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ message: `Request failed (${res.status})`, code: 'HTTP_ERROR' }))
    throw new ApiError(err.message || `Request failed (${res.status})`, err.code || 'HTTP_ERROR', res.status)
  }
  return res.json() as Promise<T>
}

export const api = {
  login: (email: string, password: string) =>
    request<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  logout: () => {
    const { refresh } = getStoredTokens()
    return request<{ status: string }>('/auth/logout', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: refresh }),
    })
  },
  me: () => request<User>('/auth/me'),
  getTransactions: (status?: string, q?: string, currency?: string) => {
    const params = new URLSearchParams()
    if (status) params.set('status', status)
    if (q) params.set('q', q)
    if (currency) params.set('currency', currency)
    params.set('page_size', '100')
    return request<PaginatedTransactions>(`/transactions?${params.toString()}`)
  },
  matchTxn: (txnId: number) => request<Suggestion[]>(`/transactions/${txnId}/match`, { method: 'POST' }),
  matchAll: () => request<{ processed: number; matched: number }>('/match-all', { method: 'POST' }),
  editSuggestion: (
    suggestionId: number,
    payload: { invoice_ids: number[]; acknowledge_variance: boolean }
  ) =>
    request<{ status: string }>(`/suggestions/${suggestionId}/edit`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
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
  getMetrics: (reportingCurrency?: string) => {
    const params = new URLSearchParams()
    if (reportingCurrency) params.set('reporting_currency', reportingCurrency)
    return request<MetricsResponse>(`/metrics?${params.toString()}`)
  },
  importCsv: (kind: 'invoices' | 'bank-statement', file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<ImportReport>(`/imports/${kind}`, { method: 'POST', body: form })
  },
  getFxRates: () => request<FxRateItem[]>('/fx/rates'),
  createFxRate: (payload: {
    base_currency: string
    quote_currency: string
    rate: string
    as_of_date: string
  }) => request<FxRateItem>('/fx/rates', { method: 'POST', body: JSON.stringify(payload) }),
  getFeedStatus: () => request<FeedStatusItem[]>('/feeds/status'),
  getFeedEvents: () => request<FeedEventItem[]>('/feeds/events'),
  getFeedEventDetail: (id: number) => request<FeedEventItem>(`/feeds/events/${id}`),
  retryFeedEvent: (id: number) => request<{ status: string }>(`/feeds/events/${id}/retry`, { method: 'POST' }),
  getErpStatus: () => request<ErpStatusResponse>('/erp/status'),
  getErpOutbox: () => request<ErpOutboxItem[]>('/erp/outbox'),
  retryErpOutbox: (id: number) => request<{ status: string }>(`/erp/outbox/${id}/retry`, { method: 'POST' }),
  syncErpInbound: () => request<Record<string, number>>('/erp/sync-inbound', { method: 'POST' }),
  getTallyXml: async (id: number) => {
    const { access } = getStoredTokens()
    const res = await fetch(`${BASE}/erp/outbox/${id}/tally-xml`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    })
    return res.text()
  },
  getModels: () => request<ModelsResponse>('/models'),
  activateModel: (id: number) => request<{ status: string }>(`/models/${id}/activate`, { method: 'POST' }),
  rollbackModel: (id: number) => request<{ status: string }>(`/models/${id}/rollback`, { method: 'POST' }),
  resetDemo: () => request<{ status: string }>('/admin/reset-demo', { method: 'POST' }),
}
