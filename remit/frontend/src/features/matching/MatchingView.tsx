import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Play,
  Search,
  Sparkles,
  XCircle,
} from 'lucide-react'
import { RoutingBadge, TxnStatusBadge } from '../../components/Badges'
import { EmptyState, ErrorState, LoadingState } from '../../components/StateViews'
import {
  useApproveSuggestion,
  useInvoices,
  useMatchAll,
  useMatchTxn,
  useRejectSuggestion,
  useTransactions,
} from '../../hooks/useRemitQueries'
import { formatINR, formatPct } from '../../lib/format'
import type { BankTxn, Suggestion } from '../../types'

interface Props {
  onToast: (msg: string, type?: 'success' | 'error' | 'info') => void
}

export function MatchingView({ onToast }: Props) {
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [search, setSearch] = useState<string>('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [editedMap, setEditedMap] = useState<Record<number, number[]>>({})
  const [ackVarianceMap, setAckVarianceMap] = useState<Record<number, boolean>>({})

  const txnQuery = useTransactions(statusFilter || undefined, search || undefined)
  const invQuery = useInvoices()
  const matchAll = useMatchAll()
  const matchTxn = useMatchTxn()
  const approveSugg = useApproveSuggestion()
  const rejectSugg = useRejectSuggestion()

  const txns = useMemo(() => txnQuery.data?.items ?? [], [txnQuery.data])
  const invoices = useMemo(() => invQuery.data ?? [], [invQuery.data])
  const openInvoices = useMemo(
    () => invoices.filter((i) => i.status === 'open' || i.status === 'partial'),
    [invoices]
  )
  const invoiceMap = useMemo(() => {
    const map: Record<number, (typeof invoices)[number]> = {}
    for (const inv of invoices) map[inv.id] = inv
    return map
  }, [invoices])

  useEffect(() => {
    if (txns.length > 0 && (selectedId === null || !txns.some((t) => t.id === selectedId))) {
      setSelectedId(txns[0].id)
    }
  }, [txns, selectedId])

  const selectedTxn: BankTxn | null = useMemo(
    () => txns.find((t) => t.id === selectedId) ?? null,
    [txns, selectedId]
  )

  useEffect(() => {
    if (!selectedTxn) return
    setEditedMap((prev) => {
      const next = { ...prev }
      for (const s of selectedTxn.suggestions) {
        if (!next[s.id]) next[s.id] = [...s.invoice_ids]
      }
      return next
    })
  }, [selectedTxn])

  const handleApprove = async (sugg: Suggestion) => {
    const selectedIds = editedMap[sugg.id] ?? sugg.invoice_ids
    const overridden =
      selectedIds.length !== sugg.invoice_ids.length ||
      selectedIds.some((id) => !sugg.invoice_ids.includes(id))
    const ack = ackVarianceMap[sugg.id] ?? false

    try {
      const res = await approveSugg.mutateAsync({
        suggestionId: sugg.id,
        invoiceIds: overridden ? selectedIds : undefined,
        acknowledgeVariance: ack,
      })
      onToast(
        res.idempotent_replay
          ? 'Already approved (idempotent replay)'
          : `Approved match for ${selectedTxn?.payer_name ?? 'transaction'}`
      )
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Approval failed', 'error')
    }
  }

  const handleReject = async (suggId: number) => {
    try {
      await rejectSugg.mutateAsync(suggId)
      onToast('Suggestion rejected', 'info')
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Reject failed', 'error')
    }
  }

  // Keyboard shortcuts: j/k to navigate, a to approve top pending, r to reject top pending
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
      if (e.key === 'j' && txns.length > 0) {
        const idx = txns.findIndex((t) => t.id === selectedId)
        const next = txns[Math.min(txns.length - 1, idx + 1)]
        if (next) setSelectedId(next.id)
      } else if (e.key === 'k' && txns.length > 0) {
        const idx = txns.findIndex((t) => t.id === selectedId)
        const prev = txns[Math.max(0, idx - 1)]
        if (prev) setSelectedId(prev.id)
      } else if (e.key === 'a' && selectedTxn && selectedTxn.status !== 'approved') {
        const top = selectedTxn.suggestions.find((s) => s.status === 'pending')
        if (top) void handleApprove(top)
      } else if (e.key === 'r' && selectedTxn && selectedTxn.status !== 'approved') {
        const top = selectedTxn.suggestions.find((s) => s.status === 'pending')
        if (top) void handleReject(top.id)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  })

  if (txnQuery.isLoading) return <LoadingState label="Loading payment queue..." />
  if (txnQuery.isError) return <ErrorState message={txnQuery.error.message} />

  const toggleInvoice = (suggId: number, invId: number) => {
    setEditedMap((prev) => {
      const cur = prev[suggId] ?? []
      const next = cur.includes(invId) ? cur.filter((x) => x !== invId) : [...cur, invId]
      return { ...prev, [suggId]: next }
    })
  }

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search payer, note, UTR..."
              aria-label="Search transactions"
              className="pl-9 pr-3 py-1.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <option value="">All statuses</option>
            <option value="unmatched">Unmatched</option>
            <option value="suggested">Suggested</option>
            <option value="unapplied">Unapplied</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
          <span className="text-xs text-slate-400 hidden sm:inline">
            Shortcuts: j/k move, a approve, r reject
          </span>
        </div>

        <button
          onClick={() =>
            matchAll.mutate(undefined, {
              onSuccess: (r) => onToast(`Processed ${r.processed} credits, ${r.matched} matched`),
              onError: (e) => onToast(e.message, 'error'),
            })
          }
          disabled={matchAll.isPending}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50 shadow-sm"
        >
          {matchAll.isPending ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Sparkles className="w-4 h-4" />
          )}
          Match All
        </button>
      </div>

      {txns.length === 0 ? (
        <EmptyState
          title="No transactions match your filter"
          subtitle="Clear the search filter or import a bank statement CSV."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left Queue */}
          <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden max-h-[75vh] overflow-y-auto">
            <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 sticky top-0">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Bank Credits ({txns.length})
              </h2>
            </div>
            <div className="divide-y divide-slate-100">
              {txns.map((txn) => {
                const selected = txn.id === selectedId
                return (
                  <button
                    key={txn.id}
                    onClick={() => setSelectedId(txn.id)}
                    className={`w-full text-left p-4 transition hover:bg-slate-50 focus:outline-none ${
                      selected ? 'bg-indigo-50/70 border-l-4 border-l-indigo-600' : ''
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-slate-900 truncate">
                          {txn.payer_name}
                        </p>
                        <p className="text-xs text-slate-500 truncate mt-0.5">
                          {txn.txn_date} • {txn.note ? `"${txn.note}"` : 'No note'}
                        </p>
                      </div>
                      <TxnStatusBadge status={txn.status} />
                    </div>
                    <div className="mt-2 flex items-center justify-between">
                      <span className="text-base font-bold text-slate-900">
                        {formatINR(txn.amount_paise)}
                      </span>
                      {txn.best_suggestion && <RoutingBadge routing={txn.best_suggestion.routing} />}
                    </div>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Right Detail Panel */}
          <div className="lg:col-span-8 space-y-4">
            {selectedTxn && (
              <>
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2.5">
                      <h3 className="text-lg font-bold text-slate-900">{selectedTxn.payer_name}</h3>
                      <TxnStatusBadge status={selectedTxn.status} />
                      {selectedTxn.external_ref && (
                        <span className="text-xs font-mono text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
                          {selectedTxn.external_ref}
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-slate-600 mt-1">
                      Amount:{' '}
                      <span className="font-semibold text-slate-900">
                        {formatINR(selectedTxn.amount_paise)}
                      </span>
                      {' • '}Date: {selectedTxn.txn_date}
                      {' • '}Note:{' '}
                      {selectedTxn.note ? (
                        <span className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">
                          {selectedTxn.note}
                        </span>
                      ) : (
                        <span className="italic text-slate-400">empty</span>
                      )}
                    </p>
                  </div>

                  {selectedTxn.status !== 'approved' && (
                    <button
                      onClick={() =>
                        matchTxn.mutate(selectedTxn.id, {
                          onSuccess: (s) =>
                            onToast(`Generated ${s.length} suggestion(s) for ${selectedTxn.payer_name}`),
                          onError: (e) => onToast(e.message, 'error'),
                        })
                      }
                      disabled={matchTxn.isPending}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50"
                    >
                      {matchTxn.isPending ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <Play className="w-4 h-4" />
                      )}
                      Run Match
                    </button>
                  )}
                </div>

                {selectedTxn.suggestions.length === 0 ? (
                  <EmptyState
                    title="No match suggestions yet"
                    subtitle="Click Run Match or Match All to evaluate open invoices."
                  />
                ) : (
                  <div className="space-y-4">
                    {selectedTxn.suggestions.map((sugg, idx) => {
                      const selectedIds = editedMap[sugg.id] ?? sugg.invoice_ids
                      const allocatedTotal = selectedIds.reduce(
                        (acc, id) => acc + (invoiceMap[id]?.outstanding_paise ?? 0),
                        0
                      )
                      const liveVariance = selectedTxn.amount_paise - allocatedTotal
                      const absVar = Math.abs(liveVariance)
                      const pct =
                        allocatedTotal > 0 ? ((absVar / allocatedTotal) * 100).toFixed(2) : '0.00'
                      const varType =
                        liveVariance === 0 ? 'EXACT' : liveVariance < 0 ? 'SHORT' : 'EXCESS'
                      const overridden =
                        selectedIds.length !== sugg.invoice_ids.length ||
                        selectedIds.some((id) => !sugg.invoice_ids.includes(id))
                      const isActionable =
                        sugg.status === 'pending' && selectedTxn.status !== 'approved'
                      const confPct = Math.round(sugg.confidence * 100)
                      const barColor =
                        sugg.routing === 'HIGH'
                          ? 'bg-emerald-500'
                          : sugg.routing === 'REVIEW'
                          ? 'bg-amber-500'
                          : 'bg-rose-500'

                      const candidateIds = isActionable
                        ? Array.from(
                            new Set([
                              ...sugg.invoice_ids,
                              ...openInvoices
                                .filter((inv) =>
                                  sugg.invoices[0]
                                    ? inv.customer_id === sugg.invoices[0].customer_id
                                    : false
                                )
                                .map((inv) => inv.id),
                            ])
                          )
                        : sugg.invoice_ids

                      return (
                        <div
                          key={sugg.id}
                          className={`bg-white rounded-xl border p-5 shadow-sm ${
                            sugg.status === 'approved'
                              ? 'border-emerald-300 ring-1 ring-emerald-200'
                              : sugg.status === 'rejected' || sugg.status === 'stale'
                              ? 'border-slate-200 opacity-65'
                              : 'border-slate-200'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Option #{idx + 1}
                              </span>
                              <RoutingBadge routing={sugg.routing} />
                              {sugg.status !== 'pending' && (
                                <span className="text-xs font-medium uppercase px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                                  {sugg.status}
                                </span>
                              )}
                            </div>

                            <div className="flex items-center gap-3 min-w-[180px]">
                              <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
                                <div
                                  className={`h-full ${barColor} rounded-full`}
                                  style={{ width: `${confPct}%` }}
                                />
                              </div>
                              <span className="text-xs font-semibold text-slate-700 w-10 text-right">
                                {formatPct(sugg.confidence)}
                              </span>
                            </div>
                          </div>

                          {varType !== 'EXACT' && (
                            <div className="mt-3 rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 flex items-start gap-2.5">
                              <AlertTriangle className="w-4 h-4 text-rose-600 mt-0.5 shrink-0" />
                              <div className="text-xs text-rose-900">
                                <span className="font-bold">
                                  {varType} PAYMENT of {formatINR(absVar)} ({pct}%)
                                </span>
                                {' • '}
                                <span>{sugg.variance_reason}</span>
                                <div className="text-rose-700 mt-0.5">
                                  Allocated Invoices: {formatINR(allocatedTotal)} vs Payment:{' '}
                                  {formatINR(selectedTxn.amount_paise)}
                                </div>
                              </div>
                            </div>
                          )}

                          {/* Allocation Checkboxes */}
                          <div className="mt-4">
                            <p className="text-xs font-semibold text-slate-600 uppercase tracking-wider mb-2">
                              Invoices ({selectedIds.length} selected • Total{' '}
                              {formatINR(allocatedTotal)})
                            </p>
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                              {candidateIds.map((invId) => {
                                const inv = invoiceMap[invId]
                                if (!inv) return null
                                const checked = selectedIds.includes(invId)
                                return (
                                  <label
                                    key={invId}
                                    className={`flex items-center justify-between p-2.5 rounded-lg border text-xs ${
                                      checked
                                        ? 'bg-indigo-50/60 border-indigo-200'
                                        : 'bg-slate-50 border-slate-200'
                                    } ${isActionable ? 'cursor-pointer' : 'cursor-default'}`}
                                  >
                                    <div className="flex items-center gap-2">
                                      <input
                                        type="checkbox"
                                        checked={checked}
                                        disabled={!isActionable}
                                        onChange={() => toggleInvoice(sugg.id, invId)}
                                        className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                                      />
                                      <div>
                                        <span className="font-semibold text-slate-900">
                                          {inv.invoice_no}
                                        </span>
                                        <span className="text-slate-500 ml-1">
                                          ({inv.customer_name})
                                        </span>
                                        <div className="text-[11px] text-slate-500">
                                          Due {inv.due_date}
                                          {inv.days_overdue > 0 ? ` • ${inv.days_overdue}d overdue` : ''}
                                        </div>
                                      </div>
                                    </div>
                                    <span className="font-semibold text-slate-900">
                                      {formatINR(inv.outstanding_paise)}
                                    </span>
                                  </label>
                                )
                              })}
                            </div>
                          </div>

                          {/* Signal Breakdown */}
                          <div className="mt-3">
                            <p className="text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1.5">
                              Scoring Breakdown
                            </p>
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                              {sugg.reasons.map((r, i) => (
                                <div
                                  key={i}
                                  className="text-xs bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5 flex items-center justify-between gap-2"
                                >
                                  <span className="text-slate-700 truncate" title={r.detail}>
                                    <strong className="font-medium">{r.signal}:</strong> {r.detail}
                                  </span>
                                  <span className="font-mono text-[11px] text-indigo-700 shrink-0">
                                    +{Math.round(r.contribution * 100)}%
                                  </span>
                                </div>
                              ))}
                            </div>
                          </div>

                          {isActionable && (
                            <div className="mt-4 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                              {overridden && liveVariance !== 0 ? (
                                <label className="inline-flex items-center gap-2 text-xs text-rose-800 font-medium cursor-pointer">
                                  <input
                                    type="checkbox"
                                    checked={ackVarianceMap[sugg.id] ?? false}
                                    onChange={(e) =>
                                      setAckVarianceMap((p) => ({
                                        ...p,
                                        [sugg.id]: e.target.checked,
                                      }))
                                    }
                                    className="rounded border-rose-300 text-rose-600"
                                  />
                                  Acknowledge edited allocation variance ({formatINR(absVar)})
                                </label>
                              ) : (
                                <span />
                              )}

                              <div className="flex items-center gap-2">
                                <button
                                  onClick={() => handleReject(sugg.id)}
                                  disabled={rejectSugg.isPending}
                                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                                >
                                  <XCircle className="w-3.5 h-3.5 text-rose-600" />
                                  Reject
                                </button>
                                <button
                                  onClick={() => handleApprove(sugg)}
                                  disabled={approveSugg.isPending}
                                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 shadow-sm"
                                >
                                  {approveSugg.isPending ? (
                                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                  ) : (
                                    <CheckCircle2 className="w-3.5 h-3.5" />
                                  )}
                                  Approve Match
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

