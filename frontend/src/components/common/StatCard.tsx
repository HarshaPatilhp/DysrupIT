import React from 'react'

export function StatCard({
  title,
  value,
  subtitle,
  icon,
  accent = 'sky',
}: {
  title: string
  value: string | number
  subtitle?: string
  icon: React.ReactNode
  accent?: 'sky' | 'emerald' | 'amber' | 'rose' | 'indigo'
}) {
  const accentMap = {
    sky: 'text-sky-600 dark:text-sky-400 bg-sky-500/10',
    emerald: 'text-emerald-600 dark:text-emerald-400 bg-emerald-500/10',
    amber: 'text-amber-600 dark:text-amber-400 bg-amber-500/10',
    rose: 'text-rose-600 dark:text-rose-400 bg-rose-500/10',
    indigo: 'text-indigo-600 dark:text-indigo-400 bg-indigo-500/10',
  }
  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex items-start justify-between gap-3">
      <div>
        <div className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
          {title}
        </div>
        <div className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-slate-100">{value}</div>
        {subtitle && (
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{subtitle}</div>
        )}
      </div>
      <div className={`p-2.5 rounded-lg ${accentMap[accent]}`}>{icon}</div>
    </div>
  )
}
