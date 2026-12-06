import type { FollowupStage, RoutingBand, TxnStatus } from '../types'

const TXN_STYLES: Record<TxnStatus, string> = {
  unmatched: 'bg-slate-100 text-slate-700 border-slate-200',
  suggested: 'bg-blue-50 text-blue-700 border-blue-200',
  approved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  rejected: 'bg-rose-50 text-rose-700 border-rose-200',
  unapplied: 'bg-amber-50 text-amber-800 border-amber-200',
}

export function TxnStatusBadge({ status }: { status: TxnStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border capitalize ${TXN_STYLES[status]}`}
    >
      {status}
    </span>
  )
}

const ROUTING_STYLES: Record<RoutingBand, string> = {
  HIGH: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  REVIEW: 'bg-amber-100 text-amber-800 border-amber-300',
  UNCLEAR: 'bg-rose-100 text-rose-800 border-rose-300',
}

export function RoutingBadge({ routing }: { routing: RoutingBand }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${ROUTING_STYLES[routing]}`}
    >
      {routing}
    </span>
  )
}

const STAGE_STYLES: Record<FollowupStage, string> = {
  gentle: 'bg-sky-50 text-sky-700 border-sky-200',
  firm: 'bg-amber-50 text-amber-700 border-amber-200',
  escalate: 'bg-rose-50 text-rose-700 border-rose-200',
}

export function StageBadge({ stage }: { stage: FollowupStage }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border capitalize ${STAGE_STYLES[stage]}`}
    >
      {stage}
    </span>
  )
}

