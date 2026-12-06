import { useCallback, useEffect, useState } from 'react'
import {
  BrainCircuit,
  CheckCircle2,
  Coins,
  GitCompareArrows,
  LayoutDashboard,
  Loader2,
  LogOut,
  MailWarning,
  PlugZap,
  RotateCcw,
  ScrollText,
  Upload,
} from 'lucide-react'
import {
  api,
  clearTokens,
  getStoredTokens,
  pingHealth,
  setApiUnreachableHandler,
  setSessionExpiredHandler,
} from './api/client'
import { AuditView } from './features/audit/AuditView'
import { LoginView } from './features/auth/LoginView'
import { DashboardView } from './features/dashboard/DashboardView'
import { FxRatesView } from './features/fx/FxRatesView'
import { ImportView } from './features/import/ImportView'
import { IntegrationsView } from './features/integrations/IntegrationsView'
import { MatchingView } from './features/matching/MatchingView'
import { ModelView } from './features/ml/ModelView'
import { OverdueView } from './features/overdue/OverdueView'
import { useResetDemo } from './hooks/useRemitQueries'
import type { User } from './types'

type NavTab =
  | 'dashboard'
  | 'matching'
  | 'overdue'
  | 'fx'
  | 'integrations'
  | 'models'
  | 'imports'
  | 'audit'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [sessionExpired, setSessionExpired] = useState(false)
  const [serverWaking, setServerWaking] = useState(false)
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

  const retryHealth = useCallback(async () => {
    const ok = await pingHealth()
    if (ok) {
      setServerWaking(false)
    }
  }, [])

  useEffect(() => {
    setSessionExpiredHandler(() => {
      setUser(null)
      setSessionExpired(true)
    })
    setApiUnreachableHandler(() => {
      setServerWaking(true)
    })
    pingHealth().then((ok) => {
      if (!ok) setServerWaking(true)
    })
    const { access } = getStoredTokens()
    if (!access) {
      setCheckingAuth(false)
      return
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => {
        clearTokens()
        setUser(null)
      })
      .finally(() => setCheckingAuth(false))
  }, [])

  useEffect(() => {
    if (!serverWaking) return
    const timer = window.setInterval(() => {
      void retryHealth()
    }, 4000)
    return () => window.clearInterval(timer)
  }, [serverWaking, retryHealth])

  if (serverWaking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-4">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm max-w-md w-full p-6 text-center space-y-4">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-600 mx-auto" />
          <div className="space-y-1">
            <h1 className="text-base font-semibold text-slate-900">
              The server is starting up, this can take up to a minute
            </h1>
            <p className="text-xs text-slate-500">
              Retrying automatically every few seconds...
            </p>
          </div>
          <button
            onClick={() => void retryHealth()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-700"
          >
            <RotateCcw className="w-4 h-4" />
            Retry now
          </button>
        </div>
      </div>
    )
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-500 gap-2 text-sm">
        <Loader2 className="w-5 h-5 animate-spin text-indigo-600" />
        <span>Verifying session...</span>
      </div>
    )
  }

  if (!user) {
    return (
      <LoginView
        sessionExpired={sessionExpired}
        onLogin={(u) => {
          setSessionExpired(false)
          setUser(u)
        }}
      />
    )
  }

  const navItems: Array<{ id: NavTab; label: string; icon: typeof LayoutDashboard; adminOnly?: boolean }> = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'matching', label: 'Matching', icon: GitCompareArrows },
    { id: 'overdue', label: 'Overdue', icon: MailWarning },
    { id: 'fx', label: 'FX Rates', icon: Coins },
    { id: 'integrations', label: 'Integrations', icon: PlugZap },
    { id: 'models', label: 'Ranker Model', icon: BrainCircuit },
    { id: 'imports', label: 'Imports', icon: Upload, adminOnly: true },
    { id: 'audit', label: 'Audit', icon: ScrollText },
  ]

  const visibleNav = navItems.filter((n) => !n.adminOnly || user.role === 'ADMIN')

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <aside className="w-56 bg-white border-r border-slate-200 flex flex-col justify-between shrink-0">
        <div>
          <div className="h-16 px-4 flex items-center gap-2.5 border-b border-slate-200">
            <div className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-sm">
              R
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900 leading-none">Remit v2</p>
              <p className="text-[11px] text-slate-500 mt-0.5">AR Matching Agent</p>
            </div>
          </div>

          <nav className="p-3 space-y-1" aria-label="Main navigation">
            {visibleNav.map((item) => {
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

        <div className="p-3 border-t border-slate-200 space-y-2.5">
          <div className="px-2 py-1.5 rounded-lg bg-slate-50 border border-slate-200">
            <p className="text-xs font-medium text-slate-900 truncate">{user.email}</p>
            <span className="inline-block mt-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-indigo-100 text-indigo-800">
              {user.role}
            </span>
          </div>

          {user.role === 'ADMIN' && (
            <button
              onClick={() =>
                resetDemo.mutate(undefined, {
                  onSuccess: () => showToast('Demo data reset'),
                  onError: (e) => showToast(e.message, 'error'),
                })
              }
              disabled={resetDemo.isPending}
              className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {resetDemo.isPending ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <RotateCcw className="w-3.5 h-3.5" />
              )}
              Reset Demo Data
            </button>
          )}

          <button
            onClick={async () => {
              await api.logout().catch(() => {})
              clearTokens()
              setUser(null)
            }}
            className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:bg-slate-100"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 p-6 overflow-y-auto">
        {tab === 'dashboard' && <DashboardView />}
        {tab === 'matching' && <MatchingView role={user.role} onToast={showToast} />}
        {tab === 'overdue' && <OverdueView onToast={showToast} />}
        {tab === 'fx' && <FxRatesView role={user.role} onToast={showToast} />}
        {tab === 'integrations' && <IntegrationsView role={user.role} onToast={showToast} />}
        {tab === 'models' && <ModelView role={user.role} onToast={showToast} />}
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
