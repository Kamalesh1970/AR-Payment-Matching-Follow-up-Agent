import { AlertCircle, Inbox, Loader2 } from 'lucide-react'

export function LoadingState({ label = 'Loading...' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center h-56 text-slate-500 gap-2 text-sm">
      <Loader2 className="w-5 h-5 animate-spin text-indigo-600" />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="bg-white rounded-xl border border-dashed border-slate-300 p-10 text-center">
      <Inbox className="w-8 h-8 text-slate-400 mx-auto mb-2" />
      <p className="text-sm font-medium text-slate-700">{title}</p>
      <p className="text-xs text-slate-500 mt-1">{subtitle}</p>
    </div>
  )
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="bg-rose-50 rounded-xl border border-rose-200 p-6 flex items-center gap-3 text-rose-800 text-sm">
      <AlertCircle className="w-5 h-5 shrink-0 text-rose-600" />
      <span>{message}</span>
    </div>
  )
}

