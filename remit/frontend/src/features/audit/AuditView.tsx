import { useState } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../../components/StateViews'
import { useAudit } from '../../hooks/useRemitQueries'

export function AuditView() {
  const [entity, setEntity] = useState('')
  const query = useAudit(entity || undefined)

  if (query.isLoading) return <LoadingState label="Loading audit trail..." />
  if (query.isError) return <ErrorState message={query.error.message} />

  const items = query.data?.items ?? []

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-5 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Audit Trail ({query.data?.total ?? 0})</h2>
          <p className="text-xs text-slate-500">
            Immutable log of every match, approval, rejection, import, and follow-up draft
          </p>
        </div>
        <select
          value={entity}
          onChange={(e) => setEntity(e.target.value)}
          aria-label="Filter audit by entity"
          className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
        >
          <option value="">All entities</option>
          <option value="suggestion">Suggestions</option>
          <option value="bank_txn">Bank Txns</option>
          <option value="invoice">Invoices</option>
          <option value="system">System</option>
        </select>
      </div>

      {items.length === 0 ? (
        <div className="p-6">
          <EmptyState title="No audit events" subtitle="Actions will appear here as they happen." />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="uppercase text-slate-500 bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-medium">Timestamp</th>
                <th className="px-4 py-3 font-medium">Actor</th>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">Entity</th>
                <th className="px-4 py-3 font-medium">After State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-mono text-slate-500 whitespace-nowrap">
                    {ev.created_at.slice(0, 19).replace('T', ' ')}
                  </td>
                  <td className="px-4 py-3 text-slate-700">{ev.actor}</td>
                  <td className="px-4 py-3">
                    <span className="px-2 py-0.5 rounded bg-slate-100 font-mono font-semibold text-slate-800">
                      {ev.action}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {ev.entity_type} #{ev.entity_id}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600 max-w-md truncate">
                    {JSON.stringify(ev.after)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

