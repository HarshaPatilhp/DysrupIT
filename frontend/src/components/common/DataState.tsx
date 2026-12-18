import React from 'react'
import { AlertCircle, Inbox, Loader2 } from 'lucide-react'

export function LoadingState({ message = 'Loading data...' }: { message?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-slate-500 dark:text-slate-400">
      <Loader2 className="w-6 h-6 animate-spin text-sky-500 mb-2" />
      <span className="text-sm">{message}</span>
    </div>
  )
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 p-4 flex items-center justify-between gap-4 text-rose-800 dark:text-rose-200 text-sm">
      <div className="flex items-center gap-2.5">
        <AlertCircle className="w-5 h-5 shrink-0 text-rose-500" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="px-3 py-1 rounded border border-rose-400/50 hover:bg-rose-100 dark:hover:bg-rose-900/50 text-xs font-medium"
        >
          Retry
        </button>
      )}
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center">
      <Inbox className="w-8 h-8 mx-auto text-slate-400 mb-2" />
      <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-200">{title}</h3>
      <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
