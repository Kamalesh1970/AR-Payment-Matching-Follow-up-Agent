import { AlertTriangle, CheckCircle2, RotateCcw } from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../../api/client'
import { EmptyState, ErrorState, LoadingState } from '../../components/StateViews'
import { useInvalidateAll, useModels } from '../../hooks/useRemitQueries'
import type { UserRole } from '../../types'

interface Props {
  role: UserRole
  onToast: (msg: string, type?: 'success' | 'error' | 'info') => void
}

export function ModelView({ role, onToast }: Props) {
  const query = useModels()
  const invalidate = useInvalidateAll()

  if (query.isLoading) return <LoadingState label="Loading ranker models..." />
  if (query.isError) return <ErrorState message={query.error.message} />

  const data = query.data!
  const isAdmin = role === 'ADMIN'
  const active = data.models.find((m) => m.is_active) ?? data.models[0]

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Calibrated Ranker ({data.ml_mode.toUpperCase()} mode)
          </h2>
          <p className="text-xs text-slate-500">
            Shadow mode logs learned scores alongside rule scores without changing routing. Human approval remains mandatory.
          </p>
        </div>
        <span className="text-xs font-mono px-2.5 py-1 rounded bg-slate-100 text-slate-700">
          feature_version={data.feature_version}
        </span>
      </div>

      {data.models.length === 0 ? (
        <EmptyState
          title="No trained models yet"
          subtitle="Run python -m app.ml.train in backend/ after collecting or generating training rows."
        />
      ) : (
        <>
          {active?.is_synthetic && (
            <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 flex items-center gap-2.5 text-xs text-amber-900">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
              <span>
                <strong>Synthetic Data Notice:</strong> Model {active.version} was trained on synthetic decision history for demo purposes. Do not interpret metrics as live production performance.
              </span>
            </div>
          )}

          {active && active.metrics.calibration_curve.length > 0 && (
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                Calibration Curve ({active.version})
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Brier: {active.metrics.brier_score} vs Rule Baseline: {active.metrics.baseline_brier_score} • Val Precision: {active.metrics.val_precision} • Val Recall: {active.metrics.val_recall}
              </p>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={active.metrics.calibration_curve}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="pred" tick={{ fontSize: 12 }} />
                    <YAxis domain={[0, 1]} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="true" stroke="#4f46e5" strokeWidth={2} name="Observed Rate" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="uppercase text-slate-500 bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Version</th>
                  <th className="px-4 py-3">Algorithm</th>
                  <th className="px-4 py-3">Rows</th>
                  <th className="px-4 py-3">Brier</th>
                  <th className="px-4 py-3">Precision</th>
                  <th className="px-4 py-3">Status</th>
                  {isAdmin && <th className="px-4 py-3 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.models.map((m) => (
                  <tr key={m.id}>
                    <td className="px-4 py-3 font-mono font-medium">
                      {m.version}{' '}
                      {m.is_synthetic && (
                        <span className="ml-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px]">
                          SYNTHETIC
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">{m.algorithm} ({m.calibration_method})</td>
                    <td className="px-4 py-3">{m.training_rows_count}</td>
                    <td className="px-4 py-3">{m.metrics.brier_score}</td>
                    <td className="px-4 py-3">{m.metrics.val_precision}</td>
                    <td className="px-4 py-3">
                      {m.is_active ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Active
                        </span>
                      ) : (
                        <span className="text-slate-500">Inactive</span>
                      )}
                    </td>
                    {isAdmin && (
                      <td className="px-4 py-3 text-right">
                        {m.is_active ? (
                          <button
                            onClick={async () => {
                              await api.rollbackModel(m.id)
                              await invalidate()
                              onToast(`Rolled back ${m.version}`, 'info')
                            }}
                            className="inline-flex items-center gap-1 text-rose-600 hover:underline"
                          >
                            <RotateCcw className="w-3.5 h-3.5" /> Rollback
                          </button>
                        ) : (
                          <button
                            onClick={async () => {
                              try {
                                await api.activateModel(m.id)
                                await invalidate()
                                onToast(`Activated ${m.version}`)
                              } catch (err) {
                                onToast(err instanceof Error ? err.message : 'Activation failed', 'error')
                              }
                            }}
                            className="text-indigo-600 hover:underline font-medium"
                          >
                            Activate
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

