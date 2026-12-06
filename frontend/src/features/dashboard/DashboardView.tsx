import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ErrorState, LoadingState } from '../../components/StateViews'
import { useMetrics } from '../../hooks/useRemitQueries'
import { formatCurrency, formatPct } from '../../lib/format'

const PIE_COLORS = ['#10b981', '#f59e0b', '#f43f5e']

export function DashboardView() {
  const [reportingCurrency, setReportingCurrency] = useState('INR')
  const query = useMetrics(reportingCurrency)
  if (query.isLoading) return <LoadingState label="Loading AR metrics..." />
  if (query.isError) return <ErrorState message={query.error.message} />

  const m = query.data!
  const repCur = m.reporting_currency || reportingCurrency
  const ageingData = [
    { bucket: '0-7 days', amount: m.ageing_buckets_paise['0-7'] },
    { bucket: '8-21 days', amount: m.ageing_buckets_paise['8-21'] },
    { bucket: '22+ days', amount: m.ageing_buckets_paise['22+'] },
  ]
  const confData = [
    { name: 'HIGH', value: m.confidence_distribution.HIGH },
    { name: 'REVIEW', value: m.confidence_distribution.REVIEW },
    { name: 'UNCLEAR', value: m.confidence_distribution.UNCLEAR },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-white rounded-xl border border-slate-200 px-4 py-3 shadow-sm">
        <div className="text-xs text-slate-600">
          Reporting Currency: <strong>{repCur}</strong>
          {m.includes_converted_amounts && (
            <span className="ml-2 px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-medium">
              Includes FX-converted amounts
            </span>
          )}
        </div>
        <select
          value={reportingCurrency}
          onChange={(e) => setReportingCurrency(e.target.value)}
          aria-label="Reporting currency"
          className="px-2.5 py-1 text-xs border border-slate-300 rounded-lg bg-white"
        >
          <option value="INR">INR</option>
          <option value="USD">USD</option>
          <option value="EUR">EUR</option>
        </select>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500 uppercase">Open Receivables</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {formatCurrency(m.open_receivables_paise, repCur)}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500 uppercase">Overdue Amount</p>
          <p className="mt-2 text-2xl font-bold text-rose-600">
            {formatCurrency(m.overdue_paise, repCur)}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500 uppercase">Unmatched / Unapplied</p>
          <p className="mt-2 text-2xl font-bold text-amber-600">{m.unmatched_count}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500 uppercase">Auto-Suggest Rate</p>
          <p className="mt-2 text-2xl font-bold text-indigo-600">
            {formatPct(m.auto_suggest_rate)}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500 uppercase">Human Override Rate</p>
          <p className="mt-2 text-2xl font-bold text-slate-800">{formatPct(m.override_rate)}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-1">Ageing Buckets</h3>
          <p className="text-xs text-slate-500 mb-4">Overdue open invoices by days past due</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={ageingData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="bucket" tick={{ fontSize: 12 }} />
                <YAxis tickFormatter={(v) => `${Math.round(Number(v) / 100000)}k`} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(val) => [formatCurrency(Number(val), repCur), 'Overdue']} />
                <Bar dataKey="amount" fill="#4f46e5" radius={[6, 6, 0, 0]} barSize={52} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-1">Match Confidence Distribution</h3>
          <p className="text-xs text-slate-500 mb-4">
            Approval rate: {formatPct(m.approval_rate)} • Avg apply time: {m.avg_time_to_apply_sec}s
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={confData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={85} label>
                  {confData.map((entry, idx) => (
                    <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  )
}

