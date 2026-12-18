import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Plus, Search } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { InvestigationDetailOut, InvestigationListItem, UserBrief } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'

const STATUSES = ['New', 'Active', 'Under Review', 'Pending Verification', 'Escalated', 'Closed']
const PRIORITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']

export function InvestigationsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const canCreate = user?.role_name === 'ADMIN' || user?.role_name === 'INVESTIGATOR'

  const [items, setItems] = useState<InvestigationListItem[]>([])
  const [directory, setDirectory] = useState<UserBrief[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [searchQ, setSearchQ] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('')

  const [createOpen, setCreateOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [category, setCategory] = useState('Cyber & Digital Incident')
  const [priority, setPriority] = useState<'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'>('MEDIUM')
  const [leadId, setLeadId] = useState<string>('')
  const [summary, setSummary] = useState('')
  const [isSynthetic, setIsSynthetic] = useState(true)
  const [creating, setCreating] = useState(false)
  const [formErr, setFormErr] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (searchQ.trim()) params.set('q', searchQ.trim())
      if (statusFilter) params.set('status', statusFilter)
      if (priorityFilter) params.set('priority', priorityFilter)
      const [rows, dir] = await Promise.all([
        api.get<InvestigationListItem[]>(`/api/investigations?${params.toString()}`),
        api.get<UserBrief[]>('/api/users/directory'),
      ])
      setItems(rows)
      setDirectory(dir)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load investigations.')
    } finally {
      setLoading(false)
    }
  }, [searchQ, statusFilter, priorityFilter])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setFormErr(null)
    setCreating(true)
    try {
      const created = await api.post<InvestigationDetailOut>('/api/investigations', {
        title,
        description,
        category,
        priority,
        status: 'New',
        lead_investigator_id: leadId ? Number(leadId) : undefined,
        summary,
        is_synthetic: isSynthetic,
      })
      setCreateOpen(false)
      navigate(`/investigations/${created.id}`)
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : 'Failed to create investigation.')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Investigation Management</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Central TOI investigation registry linking personnel, forensic evidence, OSINT findings, and reports.
          </p>
        </div>
        {canCreate && (
          <button
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
          >
            <Plus className="w-4 h-4" />
            Create Investigation
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-56">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            placeholder="Filter by code, title, or description..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-transparent"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Priorities</option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading authorized investigations..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No investigations found"
          description="Adjust your search filters or create a new investigation to begin collecting forensic evidence and OSINT intelligence."
        />
      ) : (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
                <tr>
                  <th className="text-left px-4 py-3">Investigation ID</th>
                  <th className="text-left px-4 py-3">Title &amp; Category</th>
                  <th className="text-left px-4 py-3">Lead</th>
                  <th className="text-left px-4 py-3">Priority</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-left px-4 py-3">Progress</th>
                  <th className="text-left px-4 py-3">Linked Items</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-mono text-xs text-sky-600 dark:text-sky-400 whitespace-nowrap">
                      <Link to={`/investigations/${inv.id}`} className="hover:underline">
                        {inv.investigation_code}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <Link to={`/investigations/${inv.id}`} className="font-semibold hover:underline">
                        {inv.title}
                      </Link>
                      <div className="text-xs text-slate-500 mt-0.5 flex items-center gap-2">
                        <span>{inv.category}</span>
                        {inv.is_synthetic && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-600 dark:text-amber-300 text-[10px]">
                            Synthetic Demo
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {inv.lead_investigator?.full_name || 'Unassigned'}
                    </td>
                    <td className="px-4 py-3">
                      <Badge label={inv.priority} />
                    </td>
                    <td className="px-4 py-3">
                      <Badge label={inv.status} />
                    </td>
                    <td className="px-4 py-3 w-36">
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                          <div
                            className="h-full bg-sky-600 rounded-full"
                            style={{ width: `${inv.progress_percent}%` }}
                          />
                        </div>
                        <span className="text-xs font-mono">{inv.progress_percent}%</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                      {inv.evidence_count} evidence • {inv.osint_finding_count} OSINT
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal open={createOpen} title="Create New Investigation" onClose={() => setCreateOpen(false)} wide>
        <form onSubmit={handleCreate} className="space-y-4">
          {formErr && (
            <div className="p-2.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-300 text-xs">{formErr}</div>
          )}
          <div>
            <label className="block text-xs font-medium mb-1">Investigation Title</label>
            <input
              type="text"
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Suspected Vendor Portal Impersonation Review"
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Category</label>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Priority</label>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL')}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Lead Investigator</label>
              <select
                value={leadId}
                onChange={(e) => setLeadId(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="">Assign to myself</option>
                {directory
                  .filter((u) => u.role_name !== 'VIEWER')
                  .map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} ({u.role_name})
                    </option>
                  ))}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Description</label>
            <textarea
              required
              minLength={5}
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Scope, reported indicators, and investigation objectives..."
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Initial Executive Summary (Optional)</label>
            <textarea
              rows={2}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={isSynthetic}
              onChange={(e) => setIsSynthetic(e.target.checked)}
            />
            Label as synthetic demonstration investigation
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateOpen(false)}
              className="px-3.5 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating}
              className="px-4 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium"
            >
              {creating ? 'Creating...' : 'Create Investigation'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
