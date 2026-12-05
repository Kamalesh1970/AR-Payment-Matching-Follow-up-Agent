import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts'
import {
  LayoutDashboard,
  GitCompareArrows,
  MailWarning,
  ScrollText,
  RotateCcw,
  Play,
  Sparkles,
  CheckCircle2,
  XCircle,
  Copy,
  Check,
  AlertTriangle,
  X,
  Loader2,
} from 'lucide-react'
import { formatINR, getVarianceReason } from './utils/format'

const API_BASE = '/api'

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Request failed (${res.status})`)
  }
  return res.json()
}

function StatusBadge({ status }) {
  const styles = {
    unmatched: 'bg-slate-100 text-slate-700 border-slate-200',
    suggested: 'bg-blue-50 text-blue-700 border-blue-200',
    approved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    rejected: 'bg-rose-50 text-rose-700 border-rose-200',
    open: 'bg-amber-50 text-amber-700 border-amber-200',
    partial: 'bg-orange-50 text-orange-700 border-orange-200',
    paid: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  }
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border capitalize ${
        styles[status] || styles.unmatched
      }`}
    >
      {status}
    </span>
  )
}

function RoutingBadge({ routing }) {
  const styles = {
    High: 'bg-emerald-100 text-emerald-800 border-emerald-300',
    Review: 'bg-amber-100 text-amber-800 border-amber-300',
    Unclear: 'bg-rose-100 text-rose-800 border-rose-300',
  }
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        styles[routing] || styles.Unclear
      }`}
    >
      {routing}
    </span>
  )
}

function StageBadge({ stage }) {
  const styles = {
    'Gentle reminder': 'bg-sky-50 text-sky-700 border-sky-200',
    'Firm reminder': 'bg-amber-50 text-amber-700 border-amber-200',
    Escalate: 'bg-rose-50 text-rose-700 border-rose-200',
  }
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        styles[stage] || styles['Gentle reminder']
      }`}
    >
      {stage}
    </span>
  )
}

export default function App() {
  const [activeTab, setActiveTab] = useState('matching')
  const [transactions, setTransactions] = useState([])
  const [invoices, setInvoices] = useState([])
  const [overdueGroups, setOverdueGroups] = useState([])
  const [auditLogs, setAuditLogs] = useState([])
  const [selectedTxnId, setSelectedTxnId] = useState(null)
  const [editedInvoices, setEditedInvoices] = useState({})
  const [loading, setLoading] = useState(true)
  const [busyAction, setBusyAction] = useState(null)
  const [toast, setToast] = useState(null)
  const [draftModal, setDraftModal] = useState(null)
  const [copied, setCopied] = useState(false)

  const showToast = useCallback((message, type = 'success') => {
    setToast({ message, type })
    setTimeout(() => {
      setToast((prev) => (prev?.message === message ? null : prev))
    }, 3500)
  }, [])

  const loadAll = useCallback(async () => {
    try {
      const [txns, invs, overdue, audit] = await Promise.all([
        apiFetch('/transactions'),
        apiFetch('/invoices'),
        apiFetch('/overdue'),
        apiFetch('/audit'),
      ])
      setTransactions(txns)
      setInvoices(invs)
      setOverdueGroups(overdue)
      setAuditLogs(audit)
      setSelectedTxnId((prev) => {
        if (prev && txns.some((t) => t.id === prev)) return prev
        return txns.length > 0 ? txns[0].id : null
      })
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const selectedTxn = useMemo(
    () => transactions.find((t) => t.id === selectedTxnId) || null,
    [transactions, selectedTxnId]
  )

  // Initialize edited invoice selections when suggestions load
  useEffect(() => {
    if (!selectedTxn?.suggestions) return
    setEditedInvoices((prev) => {
      const next = { ...prev }
      for (const s of selectedTxn.suggestions) {
        if (!next[s.id]) {
          next[s.id] = [...s.invoice_ids]
        }
      }
      return next
    })
  }, [selectedTxn])

  const openInvoices = useMemo(
    () => invoices.filter((i) => i.status !== 'paid'),
    [invoices]
  )

  const invoiceMap = useMemo(() => {
    const map = {}
    for (const inv of invoices) map[inv.id] = inv
    return map
  }, [invoices])

  // Dashboard metrics
  const metrics = useMemo(() => {
    const totalOpen = openInvoices.reduce((acc, i) => acc + i.amount, 0)
    const overdueAmt = openInvoices
      .filter((i) => i.age_days > 0)
      .reduce((acc, i) => acc + i.amount, 0)
    const unmatchedCount = transactions.filter(
      (t) => t.status === 'unmatched'
    ).length
    const suggestedOrApproved = transactions.filter(
      (t) => t.status === 'suggested' || t.status === 'approved'
    ).length
    const autoSuggestRate =
      transactions.length > 0
        ? Math.round((suggestedOrApproved / transactions.length) * 100)
        : 0

    const buckets = [
      { bucket: '0-7 days', amount: 0, count: 0 },
      { bucket: '8-21 days', amount: 0, count: 0 },
      { bucket: '22+ days', amount: 0, count: 0 },
    ]
    for (const inv of openInvoices) {
      if (inv.age_days <= 0) continue
      if (inv.age_days <= 7) {
        buckets[0].amount += inv.amount
        buckets[0].count += 1
      } else if (inv.age_days <= 21) {
        buckets[1].amount += inv.amount
        buckets[1].count += 1
      } else {
        buckets[2].amount += inv.amount
        buckets[2].count += 1
      }
    }
    return { totalOpen, overdueAmt, unmatchedCount, autoSuggestRate, buckets }
  }, [openInvoices, transactions])

  const handleRunMatch = async (txnId) => {
    setBusyAction(`match-${txnId}`)
    try {
      const res = await apiFetch(`/transactions/${txnId}/match`, { method: 'POST' })
      // Reset edited selection for refreshed suggestions
      setEditedInvoices((prev) => {
        const next = { ...prev }
        for (const s of res.suggestions || []) {
          next[s.id] = [...s.invoice_ids]
        }
        return next
      })
      await loadAll()
      showToast(
        `Matched transaction #${txnId}: ${res.suggestions.length} suggestion(s) found`
      )
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleMatchAll = async () => {
    setBusyAction('match-all')
    try {
      const res = await apiFetch('/match-all', { method: 'POST' })
      setEditedInvoices({})
      await loadAll()
      showToast(`Processed ${res.processed} transaction(s), ${res.matched} matched`)
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleApprove = async (suggestion) => {
    const selectedIds = editedInvoices[suggestion.id] || suggestion.invoice_ids
    if (selectedIds.length === 0) {
      showToast('Select at least one invoice before approving', 'error')
      return
    }
    setBusyAction(`approve-${suggestion.id}`)
    try {
      await apiFetch(`/suggestions/${suggestion.id}/approve`, {
        method: 'POST',
        body: JSON.stringify({ invoice_ids: selectedIds }),
      })
      await loadAll()
      showToast(`Approved match for ${selectedTxn?.payer_name || 'transaction'}`)
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleReject = async (suggestionId) => {
    setBusyAction(`reject-${suggestionId}`)
    try {
      await apiFetch(`/suggestions/${suggestionId}/reject`, { method: 'POST' })
      await loadAll()
      showToast('Suggestion rejected', 'info')
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleGenerateDraft = async (invoiceId) => {
    setBusyAction(`draft-${invoiceId}`)
    try {
      const draft = await apiFetch(`/followup/draft/${invoiceId}`, { method: 'POST' })
      setDraftModal(draft)
      setCopied(false)
      await loadAll()
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleResetDemo = async () => {
    setBusyAction('reset')
    try {
      await apiFetch('/reset', { method: 'POST' })
      setEditedInvoices({})
      await loadAll()
      showToast('Demo data reset to initial state')
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const toggleInvoiceInSuggestion = (suggestionId, invoiceId) => {
    setEditedInvoices((prev) => {
      const current = prev[suggestionId] || []
      const exists = current.includes(invoiceId)
      const updated = exists
        ? current.filter((id) => id !== invoiceId)
        : [...current, invoiceId]
      return { ...prev, [suggestionId]: updated }
    })
  }

  const copyDraftToClipboard = async () => {
    if (!draftModal) return
    const text = `Subject: ${draftModal.subject}\n\n${draftModal.body}`
    await navigator.clipboard.writeText(text)
    setCopied(true)
    showToast('Follow-up draft copied to clipboard')
    setTimeout(() => setCopied(false), 2000)
  }

  const tabs = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'matching', label: 'Payment Matching', icon: GitCompareArrows },
    { id: 'overdue', label: 'Overdue Follow-up', icon: MailWarning },
    { id: 'audit', label: 'Audit Log', icon: ScrollText },
  ]

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      {/* Top Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-sm shadow-sm">
              AR
            </div>
            <div>
              <h1 className="text-base font-semibold text-slate-900 leading-tight">
                AR Payment Matching & Follow-up Agent
              </h1>
              <p className="text-xs text-slate-500">
                Deterministic reconciliation • Human-in-the-loop approval
              </p>
            </div>
          </div>

          <button
            onClick={handleResetDemo}
            disabled={busyAction === 'reset'}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50 transition"
          >
            {busyAction === 'reset' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <RotateCcw className="w-3.5 h-3.5" />
            )}
            Reset Demo Data
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex gap-1 border-t border-slate-100">
          {tabs.map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition ${
                  active
                    ? 'border-indigo-600 text-indigo-600'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                <Icon className="w-4 h-4" />
                {tab.label}
              </button>
            )
          })}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {loading ? (
          <div className="flex items-center justify-center h-64 text-slate-500 gap-2">
            <Loader2 className="w-5 h-5 animate-spin" />
            <span>Loading AR workspace...</span>
          </div>
        ) : (
          <>
            {/* TAB 1: DASHBOARD */}
            {activeTab === 'dashboard' && (
              <div className="space-y-6">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-slate-500 uppercase tracking-wider">
                      Total Open Receivables
                    </p>
                    <p className="mt-2 text-2xl font-bold text-slate-900">
                      {formatINR(metrics.totalOpen)}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {openInvoices.length} open/partial invoice(s)
                    </p>
                  </div>

                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-slate-500 uppercase tracking-wider">
                      Overdue Amount
                    </p>
                    <p className="mt-2 text-2xl font-bold text-rose-600">
                      {formatINR(metrics.overdueAmt)}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Across {overdueGroups.length} customer(s)
                    </p>
                  </div>

                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-slate-500 uppercase tracking-wider">
                      Unmatched Payments
                    </p>
                    <p className="mt-2 text-2xl font-bold text-amber-600">
                      {metrics.unmatchedCount}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Out of {transactions.length} bank transactions
                    </p>
                  </div>

                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-slate-500 uppercase tracking-wider">
                      Auto-Suggest Rate
                    </p>
                    <p className="mt-2 text-2xl font-bold text-indigo-600">
                      {metrics.autoSuggestRate}%
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Transactions with match candidates
                    </p>
                  </div>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
                  <div className="flex items-center justify-between mb-4">
                    <div>
                      <h2 className="text-base font-semibold text-slate-900">
                        Receivables Ageing Buckets
                      </h2>
                      <p className="text-xs text-slate-500">
                        Overdue open invoice totals by days past due
                      </p>
                    </div>
                  </div>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={metrics.buckets}
                        margin={{ top: 10, right: 20, left: 20, bottom: 5 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="bucket" tick={{ fontSize: 12, fill: '#475569' }} />
                        <YAxis
                          tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`}
                          tick={{ fontSize: 12, fill: '#475569' }}
                        />
                        <Tooltip
                          formatter={(value) => [formatINR(value), 'Overdue Amount']}
                        />
                        <Bar dataKey="amount" fill="#4f46e5" radius={[6, 6, 0, 0]} barSize={56} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            )}

            {/* TAB 2: PAYMENT MATCHING */}
            {activeTab === 'matching' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      Bank Statement Reconciliation
                    </h2>
                    <p className="text-xs text-slate-500">
                      Run deterministic matching and review variance before approving. Nothing is marked paid until approved.
                    </p>
                  </div>
                  <button
                    onClick={handleMatchAll}
                    disabled={busyAction === 'match-all'}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50 shadow-sm transition"
                  >
                    {busyAction === 'match-all' ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Sparkles className="w-4 h-4" />
                    )}
                    Match All
                  </button>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                  {/* Left: Bank Transactions List */}
                  <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                    <div className="px-4 py-3 border-b border-slate-200 bg-slate-50">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                        Bank Transactions ({transactions.length})
                      </h3>
                    </div>
                    {transactions.length === 0 ? (
                      <div className="p-6 text-center text-sm text-slate-500">
                        No bank transactions found.
                      </div>
                    ) : (
                      <div className="divide-y divide-slate-100">
                        {transactions.map((txn) => {
                          const isSelected = txn.id === selectedTxnId
                          return (
                            <button
                              key={txn.id}
                              onClick={() => setSelectedTxnId(txn.id)}
                              className={`w-full text-left p-4 transition hover:bg-slate-50 ${
                                isSelected
                                  ? 'bg-indigo-50/70 border-l-4 border-l-indigo-600'
                                  : ''
                              }`}
                            >
                              <div className="flex items-start justify-between gap-2">
                                <div>
                                  <p className="text-sm font-semibold text-slate-900">
                                    {txn.payer_name}
                                  </p>
                                  <p className="text-xs text-slate-500 mt-0.5">
                                    {txn.date} • {txn.note ? `"${txn.note}"` : 'No note'}
                                  </p>
                                </div>
                                <StatusBadge status={txn.status} />
                              </div>
                              <div className="mt-2 flex items-center justify-between">
                                <span className="text-base font-bold text-slate-900">
                                  {formatINR(txn.amount)}
                                </span>
                                {txn.best_suggestion && (
                                  <span className="text-xs text-slate-500">
                                    Top: {Math.round(txn.best_suggestion.confidence * 100)}%
                                  </span>
                                )}
                              </div>
                            </button>
                          )
                        })}
                      </div>
                    )}
                  </div>

                  {/* Right: Selected Transaction Details & Suggestions */}
                  <div className="lg:col-span-8 space-y-4">
                    {!selectedTxn ? (
                      <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-slate-500">
                        Select a bank transaction on the left to inspect matches.
                      </div>
                    ) : (
                      <>
                        {/* Selected Payment Header */}
                        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
                          <div>
                            <div className="flex items-center gap-2.5">
                              <h3 className="text-lg font-bold text-slate-900">
                                {selectedTxn.payer_name}
                              </h3>
                              <StatusBadge status={selectedTxn.status} />
                            </div>
                            <p className="text-sm text-slate-600 mt-1">
                              Payment: <span className="font-semibold text-slate-900">{formatINR(selectedTxn.amount)}</span>
                              {' • '}Date: {selectedTxn.date}
                              {' • '}Note: {selectedTxn.note ? <span className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">{selectedTxn.note}</span> : <span className="italic text-slate-400">empty</span>}
                            </p>
                          </div>

                          {selectedTxn.status !== 'approved' && (
                            <button
                              onClick={() => handleRunMatch(selectedTxn.id)}
                              disabled={busyAction === `match-${selectedTxn.id}`}
                              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm font-medium bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50 transition"
                            >
                              {busyAction === `match-${selectedTxn.id}` ? (
                                <Loader2 className="w-4 h-4 animate-spin" />
                              ) : (
                                <Play className="w-4 h-4" />
                              )}
                              Run Match
                            </button>
                          )}
                        </div>

                        {/* Suggestions List */}
                        {selectedTxn.suggestions.length === 0 ? (
                          <div className="bg-white rounded-xl border border-dashed border-slate-300 p-8 text-center">
                            <p className="text-sm font-medium text-slate-700">
                              No match suggestions generated yet.
                            </p>
                            <p className="text-xs text-slate-500 mt-1">
                              Click "Run Match" or "Match All" to find candidate invoice combinations.
                            </p>
                          </div>
                        ) : (
                          <div className="space-y-4">
                            {selectedTxn.suggestions.map((sugg, idx) => {
                              const selectedIds = editedInvoices[sugg.id] || sugg.invoice_ids
                              const allocatedTotal = selectedIds.reduce(
                                (sum, id) => sum + (invoiceMap[id]?.amount || 0),
                                0
                              )
                              const liveVariance = allocatedTotal - selectedTxn.amount
                              const absVar = Math.abs(liveVariance)
                              const varPct =
                                allocatedTotal > 0
                                  ? ((absVar / allocatedTotal) * 100).toFixed(2)
                                  : '0.00'
                              const varType = liveVariance > 0 ? 'SHORT' : 'EXCESS'
                              const varReason = getVarianceReason(liveVariance, allocatedTotal)
                              const confPct = Math.round(sugg.confidence * 100)
                              const barColor =
                                sugg.routing === 'High'
                                  ? 'bg-emerald-500'
                                  : sugg.routing === 'Review'
                                  ? 'bg-amber-500'
                                  : 'bg-rose-500'

                              const isActionable =
                                sugg.status === 'pending' &&
                                selectedTxn.status !== 'approved'

                              return (
                                <div
                                  key={sugg.id}
                                  className={`bg-white rounded-xl border p-5 shadow-sm transition ${
                                    sugg.status === 'approved'
                                      ? 'border-emerald-300 ring-1 ring-emerald-200'
                                      : sugg.status === 'rejected'
                                      ? 'border-slate-200 opacity-60'
                                      : 'border-slate-200'
                                  }`}
                                >
                                  <div className="flex flex-wrap items-center justify-between gap-3">
                                    <div className="flex items-center gap-2.5">
                                      <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                        Suggestion #{idx + 1}
                                      </span>
                                      <RoutingBadge routing={sugg.routing} />
                                      {sugg.status !== 'pending' && (
                                        <StatusBadge status={sugg.status} />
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
                                        {confPct}%
                                      </span>
                                    </div>
                                  </div>

                                  {/* Variance Highlight Box */}
                                  {liveVariance !== 0 && (
                                    <div className="mt-3 rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 flex items-start gap-2.5">
                                      <AlertTriangle className="w-4 h-4 text-rose-600 mt-0.5 shrink-0" />
                                      <div className="text-xs text-rose-900">
                                        <span className="font-bold">
                                          {varType} PAYMENT of {formatINR(absVar)} ({varPct}%)
                                        </span>
                                        <span className="mx-1.5">•</span>
                                        <span>{varReason}</span>
                                        <div className="text-rose-700 mt-0.5">
                                          Selected Invoices Total: {formatINR(allocatedTotal)} vs Bank Payment: {formatINR(selectedTxn.amount)}
                                        </div>
                                      </div>
                                    </div>
                                  )}

                                  {/* Editable Invoice Allocation Checkboxes */}
                                  <div className="mt-4">
                                    <p className="text-xs font-semibold text-slate-600 uppercase tracking-wider mb-2">
                                      Allocated Invoices ({selectedIds.length} selected • Total {formatINR(allocatedTotal)})
                                    </p>
                                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                      {(isActionable
                                        ? // Show suggestion invoices + any other open invoices of same customer so user can adjust
                                          Array.from(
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
                                      ).map((invId) => {
                                        const inv = invoiceMap[invId]
                                        if (!inv) return null
                                        const checked = selectedIds.includes(invId)
                                        return (
                                          <label
                                            key={invId}
                                            className={`flex items-center justify-between p-2.5 rounded-lg border text-xs cursor-pointer transition ${
                                              checked
                                                ? 'bg-indigo-50/60 border-indigo-200'
                                                : 'bg-slate-50 border-slate-200'
                                            } ${!isActionable ? 'cursor-default' : ''}`}
                                          >
                                            <div className="flex items-center gap-2">
                                              <input
                                                type="checkbox"
                                                checked={checked}
                                                disabled={!isActionable}
                                                onChange={() =>
                                                  toggleInvoiceInSuggestion(sugg.id, invId)
                                                }
                                                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                                              />
                                              <div>
                                                <span className="font-semibold text-slate-900">
                                                  {inv.invoice_no}
                                                </span>
                                                <span className="text-slate-500 ml-1.5">
                                                  ({inv.customer_name})
                                                </span>
                                                <div className="text-[11px] text-slate-500">
                                                  Due {inv.due_date}
                                                  {inv.age_days > 0
                                                    ? ` • ${inv.age_days}d overdue`
                                                    : ''}
                                                </div>
                                              </div>
                                            </div>
                                            <span className="font-semibold text-slate-900">
                                              {formatINR(inv.amount)}
                                            </span>
                                          </label>
                                        )
                                      })}
                                    </div>
                                  </div>

                                  {/* Reasons */}
                                  <div className="mt-3">
                                    <p className="text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1">
                                      Match Reasons
                                    </p>
                                    <ul className="list-disc list-inside text-xs text-slate-600 space-y-0.5">
                                      {sugg.reasons.map((r, i) => (
                                        <li key={i}>{r}</li>
                                      ))}
                                    </ul>
                                  </div>

                                  {/* Action Buttons */}
                                  {isActionable && (
                                    <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end gap-2">
                                      <button
                                        onClick={() => handleReject(sugg.id)}
                                        disabled={busyAction === `reject-${sugg.id}`}
                                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                                      >
                                        <XCircle className="w-3.5 h-3.5 text-rose-600" />
                                        Reject
                                      </button>
                                      <button
                                        onClick={() => handleApprove(sugg)}
                                        disabled={busyAction === `approve-${sugg.id}`}
                                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 shadow-sm"
                                      >
                                        {busyAction === `approve-${sugg.id}` ? (
                                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                        ) : (
                                          <CheckCircle2 className="w-3.5 h-3.5" />
                                        )}
                                        Approve Match
                                      </button>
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
              </div>
            )}

            {/* TAB 3: OVERDUE FOLLOW-UP */}
            {activeTab === 'overdue' && (
              <div className="space-y-4">
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Overdue Follow-up Queue
                  </h2>
                  <p className="text-xs text-slate-500">
                    Grouped by customer. Generate templated follow-up drafts (draft only — never auto-sent).
                  </p>
                </div>

                {overdueGroups.length === 0 ? (
                  <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-slate-500 text-sm">
                    No overdue invoices! All open receivables are current.
                  </div>
                ) : (
                  <div className="space-y-4">
                    {overdueGroups.map((group) => (
                      <div
                        key={group.customer_id}
                        className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
                      >
                        <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                          <h3 className="text-sm font-semibold text-slate-900">
                            {group.customer_name}
                          </h3>
                          <span className="text-xs font-semibold text-rose-700 bg-rose-50 border border-rose-200 px-2.5 py-1 rounded-full">
                            Total Overdue: {formatINR(group.total_overdue)}
                          </span>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-sm">
                            <thead className="text-xs uppercase text-slate-500 bg-white border-b border-slate-100">
                              <tr>
                                <th className="px-5 py-2.5 font-medium">Invoice</th>
                                <th className="px-5 py-2.5 font-medium">Due Date</th>
                                <th className="px-5 py-2.5 font-medium">Amount</th>
                                <th className="px-5 py-2.5 font-medium">Days Overdue</th>
                                <th className="px-5 py-2.5 font-medium">Stage</th>
                                <th className="px-5 py-2.5 font-medium text-right">Action</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {group.invoices.map((inv) => (
                                <tr key={inv.id} className="hover:bg-slate-50/60">
                                  <td className="px-5 py-3 font-medium text-slate-900">
                                    {inv.invoice_no}{' '}
                                    {inv.status === 'partial' && (
                                      <StatusBadge status="partial" />
                                    )}
                                  </td>
                                  <td className="px-5 py-3 text-slate-600">{inv.due_date}</td>
                                  <td className="px-5 py-3 font-semibold text-slate-900">
                                    {formatINR(inv.amount)}
                                  </td>
                                  <td className="px-5 py-3 text-rose-600 font-medium">
                                    {inv.age_days} days
                                  </td>
                                  <td className="px-5 py-3">
                                    <StageBadge stage={inv.stage} />
                                  </td>
                                  <td className="px-5 py-3 text-right">
                                    <button
                                      onClick={() => handleGenerateDraft(inv.id)}
                                      disabled={busyAction === `draft-${inv.id}`}
                                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100 disabled:opacity-50"
                                    >
                                      {busyAction === `draft-${inv.id}` ? (
                                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                      ) : (
                                        <MailWarning className="w-3.5 h-3.5" />
                                      )}
                                      Generate Draft
                                    </button>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* TAB 4: AUDIT LOG */}
            {activeTab === 'audit' && (
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-5 py-4 border-b border-slate-200">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Audit Log ({auditLogs.length})
                  </h2>
                  <p className="text-xs text-slate-500">
                    Immutable record of all matching runs, approvals, rejections, and follow-up drafts
                  </p>
                </div>
                {auditLogs.length === 0 ? (
                  <div className="p-8 text-center text-sm text-slate-500">
                    No audit entries yet.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="text-xs uppercase text-slate-500 bg-slate-50 border-b border-slate-200">
                        <tr>
                          <th className="px-5 py-3 font-medium">Timestamp</th>
                          <th className="px-5 py-3 font-medium">Action</th>
                          <th className="px-5 py-3 font-medium">Details</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {auditLogs.map((log) => (
                          <tr key={log.id} className="hover:bg-slate-50/60">
                            <td className="px-5 py-3 text-xs font-mono text-slate-500 whitespace-nowrap">
                              {log.timestamp}
                            </td>
                            <td className="px-5 py-3">
                              <span className="inline-flex px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-mono text-xs font-semibold">
                                {log.action}
                              </span>
                            </td>
                            <td className="px-5 py-3 text-slate-700">{log.details}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </main>

      {/* Follow-up Draft Modal */}
      {draftModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl max-w-lg w-full overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-semibold text-slate-900">
                  Follow-up Draft — {draftModal.invoice_no}
                </h3>
                <StageBadge stage={draftModal.stage} />
              </div>
              <button
                onClick={() => setDraftModal(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3">
              <div>
                <p className="text-xs font-medium text-slate-500 uppercase">Subject</p>
                <p className="mt-1 text-sm font-semibold text-slate-900 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                  {draftModal.subject}
                </p>
              </div>
              <div>
                <p className="text-xs font-medium text-slate-500 uppercase">Message Body (Draft Only)</p>
                <pre className="mt-1 text-xs text-slate-700 whitespace-pre-wrap font-sans bg-slate-50 border border-slate-200 rounded-lg p-3 leading-relaxed">
                  {draftModal.body}
                </pre>
              </div>
            </div>
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
              <button
                onClick={() => setDraftModal(null)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 text-slate-700 hover:bg-white"
              >
                Close
              </button>
              <button
                onClick={copyDraftToClipboard}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700"
              >
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copied ? 'Copied!' : 'Copy Draft'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Toast Notification */}
      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 px-4 py-2.5 rounded-lg shadow-lg text-sm font-medium flex items-center gap-2 border ${
            toast.type === 'error'
              ? 'bg-rose-600 text-white border-rose-700'
              : toast.type === 'info'
              ? 'bg-slate-800 text-white border-slate-900'
              : 'bg-emerald-600 text-white border-emerald-700'
          }`}
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  )
}

