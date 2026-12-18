import React, { useCallback, useEffect, useState } from 'react'
import { Download, FileSpreadsheet, FileText } from 'lucide-react'
import { api, downloadFile } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { InvestigationListItem, ReportOut } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'

export function ReportsPage() {
  const { canWrite } = useAuth()
  const [reports, setReports] = useState<ReportOut[]>([])
  const [investigations, setInvestigations] = useState<InvestigationListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const [invId, setInvId] = useState('')
  const [title, setTitle] = useState('')
  const [format, setFormat] = useState<'PDF' | 'CSV'>('PDF')
  const [includeUnverified, setIncludeUnverified] = useState(true)
  const [generating, setGenerating] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [rpts, invs] = await Promise.all([
        api.get<ReportOut[]>('/api/reports'),
        api.get<InvestigationListItem[]>('/api/investigations'),
      ])
      setReports(rpts)
      setInvestigations(invs)
      if (!invId && invs.length > 0) setInvId(String(invs[0].id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load reports.')
    } finally {
      setLoading(false)
    }
  }, [invId])

  useEffect(() => {
    void load()
  }, [load])

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!invId) return
    setGenerating(true)
    setError(null)
    try {
      const created = await api.post<ReportOut>('/api/reports', {
        investigation_id: Number(invId),
        title,
        format,
        include_unverified: includeUnverified,
      })
      setTitle('')
      setMsg(`Report ${created.report_code} (${created.format}) generated with SHA-256 ${created.sha256_hash.slice(0, 16)}...`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate report.')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">Investigation Reporting Engine</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Generate formal PDF &amp; CSV reports strictly separating verified facts, automated metadata extraction, and unverified OSINT findings.
        </p>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200">
          {msg}
        </div>
      )}

      {canWrite && (
        <form
          onSubmit={handleGenerate}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold">Generate Investigation Report</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div className="md:col-span-2">
              <label className="block text-xs font-medium mb-1">Investigation</label>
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
            <div>
              <label className="block text-xs font-medium mb-1">Format</label>
              <select
                value={format}
                onChange={(e) => setFormat(e.target.value as 'PDF' | 'CSV')}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="PDF">Structured PDF Brief</option>
                <option value="CSV">CSV Evidence &amp; Intelligence Register</option>
              </select>
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                disabled={generating}
                className="w-full py-2 px-4 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
              >
                {generating ? 'Generating...' : 'Generate Report'}
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-center">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Custom report title (optional)..."
              className="px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
            <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={includeUnverified}
                onChange={(e) => setIncludeUnverified(e.target.checked)}
              />
              Include unverified / demonstration OSINT items (explicitly labeled as non-conclusive)
            </label>
          </div>
        </form>
      )}

      {loading ? (
        <LoadingState message="Loading generated reports..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : reports.length === 0 ? (
        <EmptyState title="No reports generated yet" description="Generate a PDF or CSV report above." />
      ) : (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
              <tr>
                <th className="text-left px-4 py-3">Report Code</th>
                <th className="text-left px-4 py-3">Investigation</th>
                <th className="text-left px-4 py-3">Title</th>
                <th className="text-left px-4 py-3">Format</th>
                <th className="text-left px-4 py-3">Artifact SHA-256</th>
                <th className="text-left px-4 py-3">Generated By</th>
                <th className="text-right px-4 py-3">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {reports.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs">{r.report_code}</td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-600 dark:text-sky-400">
                    {r.investigation_code}
                  </td>
                  <td className="px-4 py-3 font-medium">{r.title}</td>
                  <td className="px-4 py-3">
                    <span className="inline-flex items-center gap-1">
                      {r.format === 'PDF' ? (
                        <FileText className="w-3.5 h-3.5 text-rose-500" />
                      ) : (
                        <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-500" />
                      )}
                      <Badge label={r.format} />
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                    {r.sha256_hash.slice(0, 16)}...
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <div>{r.generated_by_name}</div>
                    <div className="text-slate-400">{new Date(r.generated_at).toLocaleString()}</div>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() =>
                        void downloadFile(
                          `/api/reports/${r.id}/download`,
                          `${r.report_code}.${r.format.toLowerCase()}`
                        )
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Download
                    </button>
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
