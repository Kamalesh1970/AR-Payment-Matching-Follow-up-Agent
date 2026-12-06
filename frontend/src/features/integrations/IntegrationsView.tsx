import { useState } from 'react'
import { FileCode2, RefreshCw, X } from 'lucide-react'
import { api } from '../../api/client'
import { ErrorState, LoadingState } from '../../components/StateViews'
import {
  useErpOutbox,
  useErpStatus,
  useFeedEvents,
  useFeedStatus,
  useInvalidateAll,
} from '../../hooks/useRemitQueries'
import type { FeedEventItem, UserRole } from '../../types'

interface Props {
  role: UserRole
  onToast: (msg: string, type?: 'success' | 'error' | 'info') => void
}

export function IntegrationsView({ role, onToast }: Props) {
  const feedStatusQ = useFeedStatus()
  const feedEventsQ = useFeedEvents()
  const erpStatusQ = useErpStatus()
  const erpOutboxQ = useErpOutbox()
  const invalidate = useInvalidateAll()

  const [xmlModal, setXmlModal] = useState<{ invoiceNo: string; xml: string } | null>(null)
  const [eventModal, setEventModal] = useState<FeedEventItem | null>(null)

  if (feedStatusQ.isLoading || erpStatusQ.isLoading) {
    return <LoadingState label="Loading integrations..." />
  }
  if (feedStatusQ.isError) return <ErrorState message={feedStatusQ.error.message} />
  if (erpStatusQ.isError) return <ErrorState message={erpStatusQ.error.message} />

  const canRetry = role === 'APPROVER' || role === 'ADMIN'
  const isAdmin = role === 'ADMIN'

  return (
    <div className="space-y-6">
      {/* Bank Feeds */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Bank Feed Webhooks</h2>
          <p className="text-xs text-slate-500">
            Signed HMAC-SHA256 ingestion via <code className="font-mono">/api/v1/feeds/&#123;provider_id&#125;/webhook</code>
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {(feedStatusQ.data ?? []).map((s) => (
            <div key={s.provider_id} className="border border-slate-200 rounded-lg p-3 text-xs space-y-1">
              <p className="font-semibold text-slate-900">{s.provider_id}</p>
              <p className="text-slate-500">Last: {s.last_event_at.slice(0, 19)}</p>
              <p>
                Processed: <strong>{s.processed}</strong> • Dead-letter:{' '}
                <strong className="text-rose-600">{s.dead_letter}</strong>
              </p>
            </div>
          ))}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="uppercase text-slate-500 bg-slate-50 border-y border-slate-200">
              <tr>
                <th className="px-3 py-2">Provider</th>
                <th className="px-3 py-2">Idempotency Key</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Retries</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(feedEventsQ.data ?? []).map((ev) => (
                <tr key={ev.id}>
                  <td className="px-3 py-2 font-medium">{ev.provider_id}</td>
                  <td className="px-3 py-2 font-mono">{ev.idempotency_key}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`px-2 py-0.5 rounded-full font-medium ${
                        ev.status === 'processed'
                          ? 'bg-emerald-50 text-emerald-700'
                          : ev.status === 'dead_letter'
                          ? 'bg-rose-50 text-rose-700'
                          : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      {ev.status}
                    </span>
                  </td>
                  <td className="px-3 py-2">{ev.retry_count}</td>
                  <td className="px-3 py-2 text-right space-x-2">
                    <button
                      onClick={async () => setEventModal(await api.getFeedEventDetail(ev.id))}
                      className="text-indigo-600 hover:underline"
                    >
                      Inspect
                    </button>
                    {isAdmin && (ev.status === 'failed' || ev.status === 'dead_letter') && (
                      <button
                        onClick={async () => {
                          await api.retryFeedEvent(ev.id)
                          await invalidate()
                          onToast(`Retried feed event #${ev.id}`)
                        }}
                        className="text-amber-700 hover:underline"
                      >
                        Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ERP Two-Way Sync */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              ERP Two-Way Sync ({erpStatusQ.data?.health.connector})
            </h2>
            <p className="text-xs text-slate-500">
              Outbox pushes approved allocations idempotently and generates Tally XML vouchers.
            </p>
          </div>
          {isAdmin && (
            <button
              onClick={async () => {
                const res = await api.syncErpInbound()
                await invalidate()
                onToast(`Inbound sync: ${res.invoices_upserted} invoices, ${res.conflicts} conflicts`)
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-white hover:bg-slate-800"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Sync Inbound ERP
            </button>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="uppercase text-slate-500 bg-slate-50 border-y border-slate-200">
              <tr>
                <th className="px-3 py-2">Invoice</th>
                <th className="px-3 py-2">Connector</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">External Ref</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(erpOutboxQ.data ?? []).map((item) => (
                <tr key={item.id}>
                  <td className="px-3 py-2 font-medium">{item.invoice_no}</td>
                  <td className="px-3 py-2">{item.connector}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`px-2 py-0.5 rounded-full font-medium ${
                        item.status === 'acknowledged'
                          ? 'bg-emerald-50 text-emerald-700'
                          : item.status === 'failed'
                          ? 'bg-rose-50 text-rose-700'
                          : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      {item.status}
                    </span>
                  </td>
                  <td className="px-3 py-2 font-mono">{item.external_reference ?? '-'}</td>
                  <td className="px-3 py-2 text-right space-x-2">
                    <button
                      onClick={async () => {
                        const xml = await api.getTallyXml(item.id)
                        setXmlModal({ invoiceNo: item.invoice_no, xml })
                      }}
                      className="inline-flex items-center gap-1 text-indigo-600 hover:underline"
                    >
                      <FileCode2 className="w-3.5 h-3.5" />
                      Tally XML
                    </button>
                    {canRetry && item.status !== 'acknowledged' && (
                      <button
                        onClick={async () => {
                          await api.retryErpOutbox(item.id)
                          await invalidate()
                          onToast(`Retried outbox #${item.id}`)
                        }}
                        className="text-amber-700 hover:underline"
                      >
                        Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {xmlModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-2xl w-full p-5 space-y-3 shadow-xl">
            <div className="flex justify-between items-center">
              <h3 className="text-sm font-semibold">Tally Receipt XML — {xmlModal.invoiceNo}</h3>
              <button onClick={() => setXmlModal(null)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <pre className="text-xs bg-slate-900 text-slate-100 p-3 rounded-lg overflow-auto max-h-96">
              {xmlModal.xml}
            </pre>
          </div>
        </div>
      )}

      {eventModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-xl w-full p-5 space-y-3 shadow-xl">
            <div className="flex justify-between items-center">
              <h3 className="text-sm font-semibold">
                Feed Event #{eventModal.id} ({eventModal.provider_id})
              </h3>
              <button onClick={() => setEventModal(null)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            {eventModal.error_message && (
              <p className="text-xs text-rose-700 bg-rose-50 p-2 rounded">{eventModal.error_message}</p>
            )}
            <pre className="text-xs bg-slate-50 border border-slate-200 p-3 rounded-lg overflow-auto max-h-80">
              {JSON.stringify(eventModal.payload, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </div>
  )
}

