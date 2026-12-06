import { useCallback, useState } from 'react'
import {
  CheckCircle2,
  GitCompareArrows,
  LayoutDashboard,
  Loader2,
  MailWarning,
  RotateCcw,
  ScrollText,
  Upload,
} from 'lucide-react'
import { AuditView } from './features/audit/AuditView'
import { DashboardView } from './features/dashboard/DashboardView'
import { ImportView } from './features/import/ImportView'
import { MatchingView } from './features/matching/MatchingView'
import { OverdueView } from './features/overdue/OverdueView'
import { useResetDemo } from './hooks/useRemitQueries'

type NavTab = 'dashboard' | 'matching' | 'overdue' | 'imports' | 'audit'

export default function App() {
  const [tab, setTab] = useState<NavTab>('matching')
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' | 'info' } | null>(
    null
  )
  const resetDemo = useResetDemo()

  const showToast = useCallback((msg: string, type: 'success' | 'error' | 'info' = 'success') => {
    setToast({ msg, type })
    setTimeout(() => {
      setToast((prev) => (prev?.msg === msg ? null : prev))
    }, 3500)
  }, [])

  const navItems: Array<{ id: NavTab; label: string; icon: typeof LayoutDashboard }> = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'matching', label: 'Matching', icon: GitCompareArrows },
    { id: 'overdue', label: 'Overdue', icon: MailWarning },
    { id: 'imports', label: 'Imports', icon: Upload },
    { id: 'audit', label: 'Audit', icon: ScrollText },
  ]

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Left Sidebar Navigation */}
      <aside className="w-56 bg-white border-r border-slate-200 flex flex-col justify-between shrink-0">
        <div>
          <div className="h-16 px-4 flex items-center gap-2.5 border-b border-slate-200">
            <div className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-sm">
              R
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900 leading-none">Remit</p>
              <p className="text-[11px] text-slate-500 mt-0.5">AR Matching Agent</p>
            </div>
          </div>

          <nav className="p-3 space-y-1" aria-label="Main navigation">
            {navItems.map((item) => {
              const Icon = item.icon
              const active = tab === item.id
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition ${
                    active
                      ? 'bg-indigo-50 text-indigo-700'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </button>
              )
            })}
          </nav>
        </div>

        <div className="p-3 border-t border-slate-200">
          <button
            onClick={() =>
              resetDemo.mutate(undefined, {
                onSuccess: () => showToast('Demo data reset'),
                onError: (e) => showToast(e.message, 'error'),
              })
            }
            disabled={resetDemo.isPending}
            className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {resetDemo.isPending ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <RotateCcw className="w-3.5 h-3.5" />
            )}
            Reset Demo Data
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-6 overflow-y-auto">
        {tab === 'dashboard' && <DashboardView />}
        {tab === 'matching' && <MatchingView onToast={showToast} />}
        {tab === 'overdue' && <OverdueView onToast={showToast} />}
        {tab === 'imports' && <ImportView onToast={showToast} />}
        {tab === 'audit' && <AuditView />}
      </main>

      {toast && (
        <div
          role="status"
          className={`fixed bottom-5 right-5 z-50 px-4 py-2.5 rounded-lg shadow-lg text-sm font-medium flex items-center gap-2 ${
            toast.type === 'error'
              ? 'bg-rose-600 text-white'
              : toast.type === 'info'
              ? 'bg-slate-800 text-white'
              : 'bg-emerald-600 text-white'
          }`}
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{toast.msg}</span>
        </div>
      )}
    </div>
  )
}

