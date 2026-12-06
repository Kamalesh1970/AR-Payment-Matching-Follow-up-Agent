import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'

export function useTransactions(status?: string, q?: string, currency?: string) {
  return useQuery({
    queryKey: ['transactions', status ?? '', q ?? '', currency ?? ''],
    queryFn: () => api.getTransactions(status, q, currency),
  })
}

export function useInvoices() {
  return useQuery({
    queryKey: ['invoices'],
    queryFn: api.getInvoices,
  })
}

export function useOverdue() {
  return useQuery({
    queryKey: ['overdue'],
    queryFn: api.getOverdue,
  })
}

export function useAudit(entity?: string) {
  return useQuery({
    queryKey: ['audit', entity ?? ''],
    queryFn: () => api.getAudit(entity),
  })
}

export function useMetrics(reportingCurrency?: string) {
  return useQuery({
    queryKey: ['metrics', reportingCurrency ?? 'INR'],
    queryFn: () => api.getMetrics(reportingCurrency),
  })
}

export function useFxRates() {
  return useQuery({ queryKey: ['fx-rates'], queryFn: api.getFxRates })
}

export function useFeedStatus() {
  return useQuery({ queryKey: ['feed-status'], queryFn: api.getFeedStatus })
}

export function useFeedEvents() {
  return useQuery({ queryKey: ['feed-events'], queryFn: api.getFeedEvents })
}

export function useErpStatus() {
  return useQuery({ queryKey: ['erp-status'], queryFn: api.getErpStatus })
}

export function useErpOutbox() {
  return useQuery({ queryKey: ['erp-outbox'], queryFn: api.getErpOutbox })
}

export function useModels() {
  return useQuery({ queryKey: ['models'], queryFn: api.getModels })
}

export function useInvalidateAll() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries()
}

export function useMatchAll() {
  const invalidate = useInvalidateAll()
  return useMutation({ mutationFn: api.matchAll, onSuccess: invalidate })
}

export function useMatchTxn() {
  const invalidate = useInvalidateAll()
  return useMutation({ mutationFn: api.matchTxn, onSuccess: invalidate })
}

export function useApproveSuggestion() {
  const invalidate = useInvalidateAll()
  return useMutation({
    mutationFn: (vars: {
      suggestionId: number
      invoiceIds?: number[]
      acknowledgeVariance?: boolean
    }) =>
      api.approveSuggestion(vars.suggestionId, {
        invoice_ids: vars.invoiceIds,
        acknowledge_variance: vars.acknowledgeVariance,
      }),
    onSuccess: invalidate,
  })
}

export function useRejectSuggestion() {
  const invalidate = useInvalidateAll()
  return useMutation({ mutationFn: api.rejectSuggestion, onSuccess: invalidate })
}

export function useResetDemo() {
  const invalidate = useInvalidateAll()
  return useMutation({ mutationFn: api.resetDemo, onSuccess: invalidate })
}

