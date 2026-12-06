import { useState } from 'react'
import { AlertTriangle, Check, Clock, Copy, MailWarning, X } from 'lucide-react'
import { api } from '../../api/client'
import { StageBadge } from '../../components/Badges'
import { EmptyState, ErrorState, LoadingState } from '../../components/StateViews'
import { useInvalidateAll, useOverdue } from '../../hooks/useRemitQueries'
import { formatINR } from '../../lib/format'
import type { FollowupDraftResponse } from '../../types'

interface Props {
  onToast: (msg: string, type?: 'success' | 'error' | 'info') => void
}

export function OverdueView({ onToast }: Props) {
  const query = useOverdue()
  const invalidate = useInvalidateAll()
  const [draftModal, setDraftModal] = useState<FollowupDraftResponse | null>(null)
  const [copied, setCopied] = useState(false)

  if (query.isLoading) return <LoadingState label="Loading overdue receivables..." />
  if (query.isError) return <ErrorState message={query.error.message} />

  const groups = query.data ?? []

  const openDraft = async (invoiceId: number) => {
    try {
      const res = await api.draftFollowup(invoiceId)
      setDraftModal(res)
      setCopied(false)
      await invalidate()
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Failed to generate draft', 'error')
    }
  }

  const snoozeInvoice = async (invoiceId: number) => {
    const dt = new Date()
    dt.setDate(dt.getDate() + 7)
    const iso = dt.toISOString().slice(0, 10)
    try {
      await api.snoozeFollowup(invoiceId, iso)
      await invalidate()
      onToast(`Snoozed reminders until ${iso}`)
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Failed to snooze', 'error')
    }
  }

  const copyDraft = async () => {
    if (!draftModal) return
    await navigator.clipboard.writeText(`Subject: ${draftModal.subject}\n\n${draftModal.body}`)
    setCopied(true)
    onToast('Draft copied to clipboard')
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="space-y-4">
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">Overdue Follow-up Queue</h2>
        <p className="text-xs text-slate-500">
          Disputed invoices are excluded. Reminders are draft-only and never auto-sent.
        </p>
      </div>

      {groups.length === 0 ? (
        <EmptyState title="No overdue invoices" subtitle="All open receivables are within due dates." />
      ) : (
        groups.map((g) => (
          <div key={g.customer_id} className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">{g.customer_name}</h3>
                <p className="text-xs text-slate-500">
                  {g.customer_email ?? 'No email address on file'}
                </p>
              </div>
              <span className="text-xs font-semibold text-rose-700 bg-rose-50 border border-rose-200 px-2.5 py-1 rounded-full">
                Overdue: {formatINR(g.total_overdue_paise)}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500 border-b border-slate-100">
                  <tr>
                    <th className="px-5 py-2.5 font-medium">Invoice</th>
                    <th className="px-5 py-2.5 font-medium">Due Date</th>
                    <th className="px-5 py-2.5 font-medium">Outstanding</th>
                    <th className="px-5 py-2.5 font-medium">Ageing</th>
                    <th className="px-5 py-2.5 font-medium">Stage</th>
                    <th className="px-5 py-2.5 font-medium text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {g.invoices.map((inv) => (
                    <tr key={inv.id} className="hover:bg-slate-50/60">
                      <td className="px-5 py-3 font-medium text-slate-900">
                        {inv.invoice_no}
                        {inv.has_stale_draft && (
                          <span className="ml-2 text-[11px] text-amber-700 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded">
                            Stale draft
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-slate-600">{inv.due_date}</td>
                      <td className="px-5 py-3 font-semibold text-slate-900">
                        {formatINR(inv.outstanding_paise)}
                      </td>
                      <td className="px-5 py-3 text-rose-600 font-medium">{inv.days_overdue}d</td>
                      <td className="px-5 py-3">
                        <StageBadge stage={inv.stage} />
                        {inv.suppressed_until && (
                          <span className="ml-2 text-[11px] text-slate-500">
                            Snoozed until {inv.suppressed_until}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-right space-x-2">
                        <button
                          onClick={() => snoozeInvoice(inv.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-slate-300 text-slate-700 hover:bg-slate-50"
                        >
                          <Clock className="w-3.5 h-3.5" />
                          Snooze 7d
                        </button>
                        <button
                          onClick={() => openDraft(inv.id)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100"
                        >
                          <MailWarning className="w-3.5 h-3.5" />
                          Generate Draft
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))
      )}

      {draftModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl max-w-lg w-full overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-semibold text-slate-900">
                  Draft — {draftModal.invoice_no}
                </h3>
                <StageBadge stage={draftModal.stage} />
              </div>
              <button onClick={() => setDraftModal(null)} aria-label="Close draft modal">
                <X className="w-4 h-4 text-slate-500" />
              </button>
            </div>
            <div className="p-5 space-y-3">
              {draftModal.missing_email_warning && (
                <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  Customer has no email on file. Copy this draft and send manually.
                </div>
              )}
              <div>
                <p className="text-xs font-medium text-slate-500 uppercase">Subject</p>
                <p className="mt-1 text-sm font-semibold text-slate-900 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                  {draftModal.subject}
                </p>
              </div>
              <div>
                <p className="text-xs font-medium text-slate-500 uppercase">Body (Draft Only)</p>
                <pre className="mt-1 text-xs text-slate-700 whitespace-pre-wrap font-sans bg-slate-50 border border-slate-200 rounded-lg p-3 leading-relaxed">
                  {draftModal.body}
                </pre>
              </div>
            </div>
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex justify-end gap-2">
              <button
                onClick={() => setDraftModal(null)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 text-slate-700"
              >
                Close
              </button>
              <button
                onClick={copyDraft}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700"
              >
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copied ? 'Copied' : 'Copy Draft'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

