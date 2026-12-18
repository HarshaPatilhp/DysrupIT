import React, { useCallback, useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { api } from '../api/client'
import type { AuditLogOut } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [resourceFilter, setResourceFilter] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (q.trim()) params.set('q', q.trim())
      if (statusFilter) params.set('status', statusFilter)
      if (resourceFilter) params.set('resource_type', resourceFilter)
      const data = await api.get<AuditLogOut[]>(`/api/audit-logs?${params.toString()}`)
      setLogs(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load audit logs.')
    } finally {
      setLoading(false)
    }
  }, [q, statusFilter, resourceFilter])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">Security &amp; Operational Audit Logs</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Append-only record of authentications, evidence operations, custody transfers, OSINT queries, and exports.
        </p>
      </div>

      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-52">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter by action, username, or resource ID..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-transparent"
          />
        </div>
        <select
          value={resourceFilter}
          onChange={(e) => setResourceFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Resource Types</option>
          <option value="auth">auth</option>
          <option value="investigation">investigation</option>
          <option value="evidence">evidence</option>
          <option value="forensic_examination">forensic_examination</option>
          <option value="osint_task">osint_task</option>
          <option value="osint_finding">osint_finding</option>
          <option value="report">report</option>
          <option value="user">user</option>
          <option value="setting">setting</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Statuses</option>
          <option value="SUCCESS">SUCCESS</option>
          <option value="DENIED">DENIED</option>
          <option value="ALERT">ALERT</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading audit log ledger..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : logs.length === 0 ? (
        <EmptyState title="No audit log entries match" description="Adjust filters to view records." />
      ) : (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
              <tr>
                <th className="text-left px-4 py-3">Timestamp UTC</th>
                <th className="text-left px-4 py-3">Actor</th>
                <th className="text-left px-4 py-3">Action</th>
                <th className="text-left px-4 py-3">Resource</th>
                <th className="text-left px-4 py-3">Status</th>
                <th className="text-left px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="px-4 py-2.5 whitespace-nowrap text-slate-500">
                    {new Date(l.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="font-semibold">@{l.actor_username}</span>{' '}
                    <Badge label={l.actor_role} />
                  </td>
                  <td className="px-4 py-2.5 font-mono font-semibold">{l.action}</td>
                  <td className="px-4 py-2.5 font-mono">
                    {l.resource_type} {l.resource_id ? `(${l.resource_id})` : ''}
                  </td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`font-semibold ${
                        l.status === 'SUCCESS'
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {l.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500 max-w-md truncate">
                    {JSON.stringify(l.details_json)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
