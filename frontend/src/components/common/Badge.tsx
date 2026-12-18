import React from 'react'

const TONE_MAP: Record<string, string> = {
  // Investigation statuses
  New: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30',
  Active: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
  'Under Review': 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30',
  'Pending Verification': 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',
  Escalated: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30',
  Closed: 'bg-slate-500/15 text-slate-600 dark:text-slate-300 border-slate-500/30',

  // Priorities / Severities
  CRITICAL: 'bg-rose-600/20 text-rose-700 dark:text-rose-300 border-rose-500/40',
  HIGH: 'bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30',
  MEDIUM: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',
  LOW: 'bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30',
  INFO: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30',

  // Integrity & Verification
  Verified: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
  MATCH: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
  BASELINE: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30',
  Mismatch: 'bg-rose-500/20 text-rose-700 dark:text-rose-300 border-rose-500/40',
  MISMATCH: 'bg-rose-500/20 text-rose-700 dark:text-rose-300 border-rose-500/40',
  Missing: 'bg-rose-500/20 text-rose-700 dark:text-rose-300 border-rose-500/40',
  MISSING: 'bg-rose-500/20 text-rose-700 dark:text-rose-300 border-rose-500/40',
  Disputed: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30',
  Unverified: 'bg-slate-500/15 text-slate-600 dark:text-slate-300 border-slate-500/30',

  // Relevance
  Relevant: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
  Irrelevant: 'bg-slate-500/15 text-slate-500 dark:text-slate-400 border-slate-500/30',
  Unreviewed: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',

  // Epistemic / Origin types
  DEMONSTRATION: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',
  LIVE_PUBLIC_API: 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/30',
  MANUAL_ENTRY: 'bg-violet-500/15 text-violet-700 dark:text-violet-300 border-violet-500/30',
  AUTOMATED_EXTRACTION: 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30',
  INVESTIGATOR_OBSERVATION: 'bg-teal-500/15 text-teal-700 dark:text-teal-300 border-teal-500/30',

  // Roles
  ADMIN: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30',
  INVESTIGATOR: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30',
  ANALYST: 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30',
  VIEWER: 'bg-slate-500/15 text-slate-600 dark:text-slate-300 border-slate-500/30',
}

export function Badge({ label, className = '' }: { label: string; className?: string }) {
  const tone =
    TONE_MAP[label] || 'bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30'
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border whitespace-nowrap ${tone} ${className}`}
    >
      {label}
    </span>
  )
}
