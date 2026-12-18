import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Clock, FolderSearch, Globe, Search } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type {
  InvestigationListItem,
  OSINTDashboardOut,
  OSINTFindingOut,
  OSINTSourceOut,
} from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { StatCard } from '../components/common/StatCard'

export function OsintResearchPage() {
  const { canWrite } = useAuth()
  const [dashboard, setDashboard] = useState<OSINTDashboardOut | null>(null)
  const [sources, setSources] = useState<OSINTSourceOut[]>([])
  const [investigations, setInvestigations] = useState<InvestigationListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [invId, setInvId] = useState('')
  const [query, setQuery] = useState('')
  const [notes, setNotes] = useState('')
  const [selectedSources, setSelectedSources] = useState<string[]>(['live_public_web'])
  const [running, setRunning] = useState(false)
  const [lastResults, setLastResults] = useState<{
    findings: OSINTFindingOut[]
    warnings: string[]
  } | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [dash, srcs, invs] = await Promise.all([
        api.get<OSINTDashboardOut>('/api/osint/dashboard'),
        api.get<OSINTSourceOut[]>('/api/osint/sources'),
        api.get<InvestigationListItem[]>('/api/investigations'),
      ])
      setDashboard(dash)
      setSources(srcs)
      setInvestigations(invs)
      const enabledKeys = srcs.filter((s) => s.is_enabled).map((s) => s.source_key)
      if (enabledKeys.length > 0) {
        setSelectedSources((prev) =>
          prev.some((k) => enabledKeys.includes(k)) ? prev : [enabledKeys[0]]
        )
      }
      if (!invId && invs.length > 0) setInvId(String(invs[0].id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load OSINT workspace.')
    } finally {
      setLoading(false)
    }
  }, [invId])

  useEffect(() => {
    void load()
  }, [load])

  const handleRunTask = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!invId || !query.trim()) return
    setRunning(true)
    setError(null)
    try {
      const res = await api.post<{ findings: OSINTFindingOut[]; warnings: string[] }>(
        '/api/osint/tasks',
        {
          investigation_id: Number(invId),
          query: query.trim(),
          source_keys: selectedSources,
          notes,
        }
      )
      setLastResults({ findings: res.findings, warnings: res.warnings })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to execute OSINT task.')
    } finally {
      setRunning(false)
    }
  }

  if (loading) return <LoadingState message="Loading OSINT intelligence workspace..." />
  if (error && !dashboard) return <ErrorBanner message={error} onRetry={() => void load()} />

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">OSINT Research Workspace &amp; Analysis Dashboard</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Lawful open-source discovery across configurable public and curated demonstration providers with strict provenance tagging.
          </p>
        </div>
        <Link
          to="/osint/findings"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
        >
          <FolderSearch className="w-3.5 h-3.5" />
          Manage &amp; Verify Findings
        </Link>
      </div>

      {error && <ErrorBanner message={error} />}

      {dashboard && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            title="Research Tasks"
            value={dashboard.total_tasks}
            subtitle="Recorded open-source queries"
            icon={<Globe className="w-5 h-5" />}
            accent="sky"
          />
          <StatCard
            title="Total Findings"
            value={dashboard.total_findings}
            subtitle={`${dashboard.relevant_findings} marked relevant`}
            icon={<FolderSearch className="w-5 h-5" />}
            accent="indigo"
          />
          <StatCard
            title="Pending Verification"
            value={dashboard.pending_verification}
            subtitle="Not yet verified conclusions"
            icon={<Clock className="w-5 h-5" />}
            accent="amber"
          />
          <StatCard
            title="Verified Findings"
            value={dashboard.verified_findings}
            subtitle="Analyst verified intelligence"
            icon={<CheckCircle2 className="w-5 h-5" />}
            accent="emerald"
          />
        </div>
      )}

      {/* Search Launcher */}
      {canWrite && (
        <form
          onSubmit={handleRunTask}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold">Execute OSINT Research Task</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Associated Investigation</label>
              <select
                required
                value={invId}
                onChange={(e) => setInvId(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                {investigations.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.investigation_code} — {i.title}
                  </option>
                ))}
              </select>
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-medium mb-1">Search Query (Domain, Entity, Indicator)</label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="e.g. meridian-pay-billing.example OR Apex Logistics"
                    className="w-full pl-9 pr-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
                  />
                </div>
                <button
                  type="submit"
                  disabled={running}
                  className="px-4 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium whitespace-nowrap"
                >
                  {running ? 'Querying...' : 'Run OSINT Task'}
                </button>
              </div>
            </div>
          </div>

          <div>
            <div className="text-xs font-medium mb-2">
              Configured Public Information Providers (Unconfigured providers do not fabricate results)
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {sources.map((src) => {
                const checked = selectedSources.includes(src.source_key)
                return (
                  <label
                    key={src.source_key}
                    className={`p-2.5 rounded-md border text-xs flex items-start gap-2 cursor-pointer ${
                      checked
                        ? 'border-sky-500 bg-sky-500/10'
                        : 'border-slate-200 dark:border-slate-800'
                    } ${!src.is_enabled ? 'opacity-60 cursor-not-allowed' : ''}`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!src.is_enabled}
                      onChange={(e) => {
                        setSelectedSources((prev) =>
                          e.target.checked
                            ? [...prev, src.source_key]
                            : prev.filter((k) => k !== src.source_key)
                        )
                      }}
                      className="mt-0.5"
                    />
                    <div>
                      <div className="font-semibold flex items-center gap-1.5 flex-wrap">
                        <span>{src.name}</span>
                        <Badge label={src.is_live_provider ? 'LIVE_PUBLIC_API' : 'DEMONSTRATION'} />
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5">{src.description}</div>
                      {!src.is_enabled && (
                        <div className="text-[10px] text-amber-500 mt-0.5">
                          {src.requires_api_key && !src.is_configured
                            ? 'API credentials not configured'
                            : 'Live outbound queries disabled in System Settings'}
                        </div>
                      )}
                    </div>
                  </label>
                )
              })}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Task Research Notes (Optional)</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Context or hypothesis for this search..."
              className="w-full px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
            />
          </div>
        </form>
      )}

      {lastResults && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/5 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">
              Latest Task Results ({lastResults.findings.length} finding(s))
            </h3>
            <Link to="/osint/findings" className="text-xs text-sky-600 dark:text-sky-400 hover:underline">
              Triage &amp; Link in Findings Manager &rarr;
            </Link>
          </div>
          {lastResults.warnings.length > 0 && (
            <div className="p-2.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-200 text-xs">
              {lastResults.warnings.join(' | ')}
            </div>
          )}
          <div className="space-y-2">
            {lastResults.findings.map((f) => (
              <div
                key={f.id}
                className="p-3 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs"
              >
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono font-bold">{f.finding_code}</span>
                  <Badge label={f.origin_type} />
                  <Badge label={f.verification_status} />
                </div>
                <div className="font-semibold text-sm mt-1">{f.title}</div>
                <p className="text-slate-600 dark:text-slate-300 mt-1">{f.retrieved_info}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {dashboard && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
            <h2 className="text-sm font-semibold mb-3">Findings by Configured Source</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dashboard.findings_by_source}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800">
              <h2 className="text-sm font-semibold">Recent Research Tasks</h2>
            </div>
            {dashboard.recent_tasks.length === 0 ? (
              <div className="p-6">
                <EmptyState title="No OSINT tasks yet" description="Run a discovery query above." />
              </div>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-64 overflow-y-auto">
                {dashboard.recent_tasks.map((t) => (
                  <div key={t.id} className="px-4 py-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold">{t.task_code}</span>
                      <Badge label={t.execution_mode} />
                    </div>
                    <div className="font-medium mt-1">Query: &ldquo;{t.query}&rdquo;</div>
                    <div className="text-slate-500 mt-0.5">
                      {t.investigation_code} • {t.result_count} findings • {t.created_by_name}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
