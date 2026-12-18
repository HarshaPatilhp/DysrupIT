import React, { useCallback, useEffect, useState } from 'react'
import { ArrowRightLeft, Lock, Search } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { CustodyEventOut, EvidenceOut, UserBrief } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'

export function ChainOfCustodyPage() {
  const { canWrite } = useAuth()
  const [events, setEvents] = useState<CustodyEventOut[]>([])
  const [evidence, setEvidence] = useState<EvidenceOut[]>([])
  const [users, setUsers] = useState<UserBrief[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const [eventType, setEventType] = useState('')
  const [searchQ, setSearchQ] = useState('')

  const [transferOpen, setTransferOpen] = useState(false)
  const [targetEvidenceId, setTargetEvidenceId] = useState('')
  const [toUserId, setToUserId] = useState('')
  const [notes, setNotes] = useState('')
  const [transferErr, setTransferErr] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (eventType) params.set('event_type', eventType)
      if (searchQ.trim()) params.set('q', searchQ.trim())
      const [evts, evs, dir] = await Promise.all([
        api.get<CustodyEventOut[]>(`/api/chain-of-custody?${params.toString()}`),
        api.get<EvidenceOut[]>('/api/evidence'),
        api.get<UserBrief[]>('/api/users/directory'),
      ])
      setEvents(evts)
      setEvidence(evs)
      setUsers(dir)
      if (!targetEvidenceId && evs.length > 0) setTargetEvidenceId(String(evs[0].id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load chain of custody.')
    } finally {
      setLoading(false)
    }
  }, [eventType, searchQ, targetEvidenceId])

  useEffect(() => {
    void load()
  }, [load])

  const handleTransfer = async (e: React.FormEvent) => {
    e.preventDefault()
    setTransferErr(null)
    try {
      const res = await api.post<CustodyEventOut>(
        `/api/chain-of-custody/evidence/${targetEvidenceId}/transfer`,
        {
          to_user_id: Number(toUserId),
          notes,
        }
      )
      setTransferOpen(false)
      setNotes('')
      setMsg(`Custody transfer recorded: ${res.event_code} (${res.evidence_code})`)
      await load()
    } catch (err) {
      setTransferErr(err instanceof Error ? err.message : 'Transfer failed.')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            Chain of Custody Ledger
            <span className="inline-flex items-center gap-1 text-[11px] font-normal px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              <Lock className="w-3 h-3" /> Append-Only
            </span>
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Immutable audit ledger of registration, downloads, SHA-256 verifications, forensic examinations, and custodian transfers.
          </p>
        </div>
        {canWrite && evidence.length > 0 && (
          <button
            onClick={() => setTransferOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
          >
            <ArrowRightLeft className="w-4 h-4" />
            Record Custody Transfer
          </button>
        )}
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200">
          {msg}
        </div>
      )}

      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-56">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            placeholder="Search COC code, SHA-256 snapshot, or notes..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-transparent"
          />
        </div>
        <select
          value={eventType}
          onChange={(e) => setEventType(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Event Types</option>
          <option value="REGISTERED">REGISTERED</option>
          <option value="INTEGRITY_VERIFIED">INTEGRITY_VERIFIED</option>
          <option value="EXAMINED">EXAMINED</option>
          <option value="DOWNLOADED">DOWNLOADED</option>
          <option value="TRANSFERRED">TRANSFERRED</option>
          <option value="LINKED_TO_FINDING">LINKED_TO_FINDING</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading chain-of-custody ledger..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : events.length === 0 ? (
        <EmptyState title="No custody events recorded" description="Register evidence to initiate custody tracking." />
      ) : (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
              <tr>
                <th className="text-left px-4 py-3">Event ID</th>
                <th className="text-left px-4 py-3">Evidence / Case</th>
                <th className="text-left px-4 py-3">Event Type</th>
                <th className="text-left px-4 py-3">Actor &amp; Transfer</th>
                <th className="text-left px-4 py-3">Integrity &amp; SHA-256</th>
                <th className="text-left px-4 py-3">Notes</th>
                <th className="text-left px-4 py-3">Timestamp UTC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {events.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-mono text-xs whitespace-nowrap">{c.event_code}</td>
                  <td className="px-4 py-3 text-xs">
                    <div className="font-mono font-semibold">{c.evidence_code}</div>
                    <div className="text-slate-500 font-mono">{c.investigation_code}</div>
                  </td>
                  <td className="px-4 py-3">
                    <Badge label={c.event_type} />
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <div className="font-medium">{c.actor_name}</div>
                    {c.from_user_name && c.to_user_name && (
                      <div className="text-slate-500 mt-0.5">
                        {c.from_user_name} &rarr; {c.to_user_name}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <Badge label={c.integrity_status} />
                    <div className="font-mono text-[10px] text-slate-500 mt-1">
                      {c.sha256_snapshot.slice(0, 16)}...
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300 max-w-sm">
                    {c.notes}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                    {new Date(c.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={transferOpen} title="Record Formal Custody Transfer" onClose={() => setTransferOpen(false)}>
        <form onSubmit={handleTransfer} className="space-y-4">
          {transferErr && (
            <div className="p-2.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-300 text-xs">{transferErr}</div>
          )}
          <div>
            <label className="block text-xs font-medium mb-1">Evidence Item</label>
            <select
              required
              value={targetEvidenceId}
              onChange={(e) => setTargetEvidenceId(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              {evidence.map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.evidence_code} — {ev.original_filename} (Current: {ev.current_custodian.full_name})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Transfer To Custodian</label>
            <select
              required
              value={toUserId}
              onChange={(e) => setToUserId(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value="">Select recipient...</option>
              {users
                .filter((u) => u.role_name !== 'VIEWER')
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.role_name})
                  </option>
                ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Transfer Justification / Notes</label>
            <textarea
              required
              minLength={3}
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g. Handing over original artifact to forensic analyst for PDF header review."
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setTransferOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Commit Transfer Event
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
