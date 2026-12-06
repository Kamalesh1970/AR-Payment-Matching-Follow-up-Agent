import { useState } from 'react'
import { Loader2, Lock } from 'lucide-react'
import { api, storeTokens } from '../../api/client'
import type { User } from '../../types'

interface Props {
  onLogin: (user: User) => void
  sessionExpired?: boolean
}

const DEMO_ACCOUNTS = [
  { label: 'Viewer', email: 'viewer@remit.local', pass: 'Viewer123!' },
  { label: 'Analyst', email: 'analyst@remit.local', pass: 'Analyst123!' },
  { label: 'Approver 1', email: 'approver@remit.local', pass: 'Approver123!' },
  { label: 'Approver 2', email: 'approver2@remit.local', pass: 'Approver123!' },
  { label: 'Admin', email: 'admin@remit.local', pass: 'Admin123!' },
]

export function LoginView({ onLogin, sessionExpired }: Props) {
  const [email, setEmail] = useState('analyst@remit.local')
  const [password, setPassword] = useState('Analyst123!')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await api.login(email, password)
      storeTokens(res.access_token, res.refresh_token)
      onLogin(res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm max-w-md w-full p-6 space-y-5">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold">
            R
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900">Sign in to Remit</h1>
            <p className="text-xs text-slate-500">AR Payment Matching & Follow-up Agent</p>
          </div>
        </div>

        {sessionExpired && (
          <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">
            Your session expired. Please sign in again.
          </div>
        )}
        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-800">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
            Sign in
          </button>
        </form>

        <div className="pt-3 border-t border-slate-100">
          <p className="text-[11px] font-medium text-slate-500 uppercase mb-2">
            Demo-only Accounts
          </p>
          <div className="flex flex-wrap gap-1.5">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                onClick={() => {
                  setEmail(acc.email)
                  setPassword(acc.pass)
                }}
                className="px-2 py-1 rounded text-xs bg-slate-100 hover:bg-slate-200 text-slate-700"
              >
                {acc.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

