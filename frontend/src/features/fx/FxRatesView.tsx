import { useState } from 'react'
import { Plus } from 'lucide-react'
import { api } from '../../api/client'
import { ErrorState, LoadingState } from '../../components/StateViews'
import { useFxRates, useInvalidateAll } from '../../hooks/useRemitQueries'
import type { UserRole } from '../../types'

interface Props {
  role: UserRole
  onToast: (msg: string, type?: 'success' | 'error' | 'info') => void
}

export function FxRatesView({ role, onToast }: Props) {
  const query = useFxRates()
  const invalidate = useInvalidateAll()
  const [base, setBase] = useState('USD')
  const [quote, setQuote] = useState('INR')
  const [rate, setRate] = useState('84.50')
  const [asOf, setAsOf] = useState(new Date().toISOString().slice(0, 10))

  if (query.isLoading) return <LoadingState label="Loading FX rates..." />
  if (query.isError) return <ErrorState message={query.error.message} />

  const rates = query.data ?? []
  const isAdmin = role === 'ADMIN'

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await api.createFxRate({ base_currency: base, quote_currency: quote, rate, as_of_date: asOf })
      await invalidate()
      onToast(`Saved FX rate ${base}->${quote} = ${rate}`)
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Failed to save FX rate', 'error')
    }
  }

  return (
    <div className="space-y-5 max-w-4xl">
      {isAdmin && (
        <form
          onSubmit={handleAdd}
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-end gap-3"
        >
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Base</label>
            <input
              value={base}
              onChange={(e) => setBase(e.target.value.toUpperCase())}
              maxLength={3}
              className="w-20 px-2.5 py-1.5 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Quote</label>
            <input
              value={quote}
              onChange={(e) => setQuote(e.target.value.toUpperCase())}
              maxLength={3}
              className="w-20 px-2.5 py-1.5 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Rate</label>
            <input
              value={rate}
              onChange={(e) => setRate(e.target.value)}
              className="w-28 px-2.5 py-1.5 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">As of Date</label>
            <input
              type="date"
              value={asOf}
              onChange={(e) => setAsOf(e.target.value)}
              className="px-2.5 py-1.5 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-700"
          >
            <Plus className="w-4 h-4" />
            Add / Update Rate
          </button>
        </form>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Manual FX Rates ({rates.length})</h2>
          <p className="text-xs text-slate-500">
            Static/manual rate table used for deterministic cross-currency matching (no live fetching).
          </p>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-500 bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="px-5 py-2.5">Pair</th>
              <th className="px-5 py-2.5">Rate</th>
              <th className="px-5 py-2.5">As Of</th>
              <th className="px-5 py-2.5">Source</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rates.map((r) => (
              <tr key={r.id}>
                <td className="px-5 py-2.5 font-semibold">
                  {r.base_currency} / {r.quote_currency}
                </td>
                <td className="px-5 py-2.5 font-mono">{r.rate}</td>
                <td className="px-5 py-2.5 text-slate-600">{r.as_of_date}</td>
                <td className="px-5 py-2.5 text-slate-500">{r.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

