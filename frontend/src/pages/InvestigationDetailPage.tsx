import React, { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  CheckCircle2,
  Download,
  FileText,
  Globe,
  HardDrive,
  Plus,
  ShieldCheck,
  UserPlus,
} from 'lucide-react'
import { api, downloadFile } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type {
  CandidateRelationshipOut,
  ExtractedEntityOut,
  IntelligenceTimelineEventOut,
  OSINTSourceOut,
  RelationshipGraphOut,
  UnifiedWorkspaceOut,
  UserBrief,
} from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'
import { ForensicLensPanel } from '../components/intelligence/ForensicLensPanel'
import { RelationshipGraphPanel } from '../components/intelligence/RelationshipGraphPanel'
import {
  ExtractedEntitiesTab,
  IntelligenceTimelineTab,
  ReviewQueueTab,
  ToiIntelligenceTab,
} from '../components/intelligence/IntelligenceWorkspaceSection'

const STATUSES = ['New', 'Active', 'Under Review', 'Pending Verification', 'Escalated', 'Closed']

export function InvestigationDetailPage() {
  const { id } = useParams<{ id: string }>()
  const { canWrite, user } = useAuth()
  const isAdminOrInvestigator = user?.role_name === 'ADMIN' || user?.role_name === 'INVESTIGATOR'

  const [workspace, setWorkspace] = useState<UnifiedWorkspaceOut | null>(null)
  const [directory, setDirectory] = useState<UserBrief[]>([])
  const [osintSources, setOsintSources] = useState<OSINTSourceOut[]>([])
  const [entities, setEntities] = useState<ExtractedEntityOut[]>([])
  const [relationships, setRelationships] = useState<CandidateRelationshipOut[]>([])
  const [graph, setGraph] = useState<RelationshipGraphOut | null>(null)
  const [intelTimeline, setIntelTimeline] = useState<IntelligenceTimelineEventOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<
    | 'overview'
    | 'forensics'
    | 'forensiclens'
    | 'osint'
    | 'entities'
    | 'intelligence'
    | 'graph'
    | 'intel_timeline'
    | 'review_queue'
    | 'timeline'
    | 'notes'
    | 'reports'
  >('overview')
  const [actionMsg, setActionMsg] = useState<string | null>(null)

  // Summary / conclusion edit
  const [summaryDraft, setSummaryDraft] = useState('')
  const [conclusionDraft, setConclusionDraft] = useState('')
  const [statusDraft, setStatusDraft] = useState('New')
  const [progressDraft, setProgressDraft] = useState(10)

  // Modals & forms
  const [assignOpen, setAssignOpen] = useState(false)
  const [assignUserId, setAssignUserId] = useState('')
  const [assignRole, setAssignRole] = useState('Investigator')

  const [uploadOpen, setUploadOpen] = useState(false)
  const [evFile, setEvFile] = useState<File | null>(null)
  const [evCategory, setEvCategory] = useState('Document')
  const [evDesc, setEvDesc] = useState('')
  const [evSource, setEvSource] = useState('')
  const [evRemarks, setEvRemarks] = useState('')

  const [osintQuery, setOsintQuery] = useState('')
  const [selectedSources, setSelectedSources] = useState<string[]>(['live_public_web'])

  const [noteType, setNoteType] = useState<'GENERAL' | 'ANALYTICAL' | 'CONCLUSION' | 'VERIFICATION'>('GENERAL')
  const [noteContent, setNoteContent] = useState('')
  const [noteVerified, setNoteVerified] = useState(false)

  const load = useCallback(async () => {
    if (!id) return
    setLoading(true)
    setError(null)
    try {
      const [ws, dir, srcs, ents, rels, gph, itl] = await Promise.all([
        api.get<UnifiedWorkspaceOut>(`/api/investigations/${id}/workspace`),
        api.get<UserBrief[]>('/api/users/directory'),
        api.get<OSINTSourceOut[]>('/api/osint/sources'),
        api.get<ExtractedEntityOut[]>(`/api/intelligence/entities?investigation_id=${id}`),
        api.get<CandidateRelationshipOut[]>(`/api/intelligence/relationships?investigation_id=${id}`),
        api.get<RelationshipGraphOut>(`/api/intelligence/graph/${id}`),
        api.get<IntelligenceTimelineEventOut[]>(`/api/intelligence/timeline/${id}`),
      ])
      setWorkspace(ws)
      setDirectory(dir)
      setOsintSources(srcs)
      const enabledKeys = srcs.filter((s) => s.is_enabled).map((s) => s.source_key)
      if (enabledKeys.length > 0) {
        setSelectedSources((prev) =>
          prev.some((k) => enabledKeys.includes(k)) ? prev : [enabledKeys[0]]
        )
      }
      setEntities(ents)
      setRelationships(rels)
      setGraph(gph)
      setIntelTimeline(itl)
      setSummaryDraft(ws.investigation.summary)
      setConclusionDraft(ws.investigation.conclusion)
      setStatusDraft(ws.investigation.status)
      setProgressDraft(ws.investigation.progress_percent)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load investigation workspace.')
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    void load()
  }, [load])

  const saveOverview = async () => {
    if (!workspace) return
    try {
      await api.patch(`/api/investigations/${workspace.investigation.id}`, {
        status: statusDraft,
        progress_percent: progressDraft,
        summary: summaryDraft,
        conclusion: conclusionDraft,
      })
      setActionMsg('Investigation overview and status saved.')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update investigation.')
    }
  }

  const handleAssign = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!workspace || !assignUserId) return
    await api.post(`/api/investigations/${workspace.investigation.id}/assignments`, {
      user_id: Number(assignUserId),
      assignment_role: assignRole,
    })
    setAssignOpen(false)
    setAssignUserId('')
    await load()
  }

  const handleUploadEvidence = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!workspace || !evFile) return
    const fd = new FormData()
    fd.append('investigation_id', String(workspace.investigation.id))
    fd.append('category', evCategory)
    fd.append('description', evDesc)
    fd.append('source_info', evSource)
    fd.append('remarks', evRemarks)
    fd.append('file', evFile)
    await api.post('/api/evidence', fd)
    setUploadOpen(false)
    setEvFile(null)
    setEvDesc('')
    setEvSource('')
    setEvRemarks('')
    setActionMsg('Evidence registered with SHA-256 baseline and Chain of Custody entry.')
    await load()
  }

  const handleVerifyIntegrity = async (evidenceId: number) => {
    const res = await api.post<{ verification_status: string; evidence_code: string }>(
      `/api/evidence/${evidenceId}/verify-integrity`
    )
    setActionMsg(`${res.evidence_code} SHA-256 integrity verification: ${res.verification_status}`)
    await load()
  }

  const handleRunOsint = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!workspace || !osintQuery.trim()) return
    const res = await api.post<{ findings: unknown[]; warnings: string[] }>('/api/osint/tasks', {
      investigation_id: workspace.investigation.id,
      query: osintQuery.trim(),
      source_keys: selectedSources,
    })
    setOsintQuery('')
    setActionMsg(
      `OSINT task completed: ${res.findings.length} finding(s) recorded.${
        res.warnings.length ? ' Warnings: ' + res.warnings.join(' ') : ''
      }`
    )
    await load()
  }

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!workspace || !noteContent.trim()) return
    await api.post(`/api/investigations/${workspace.investigation.id}/notes`, {
      note_type: noteType,
      content: noteContent,
      is_verified_fact: noteVerified,
    })
    setNoteContent('')
    setNoteVerified(false)
    await load()
  }

  const handleGenerateReport = async (format: 'PDF' | 'CSV') => {
    if (!workspace) return
    const rpt = await api.post<{ report_code: string }>('/api/reports', {
      investigation_id: workspace.investigation.id,
      format,
      include_unverified: true,
    })
    setActionMsg(`Generated ${format} report ${rpt.report_code}.`)
    await load()
  }

  if (loading) return <LoadingState message="Loading unified investigation workspace..." />
  if (error || !workspace) return <ErrorBanner message={error || 'Workspace unavailable'} onRetry={() => void load()} />

  const inv = workspace.investigation

  return (
    <div className="space-y-5">
      {inv.is_synthetic && (
        <div className="rounded-lg border border-amber-400/50 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200 flex items-center justify-between">
          <span>
            <strong>SYNTHETIC DEMONSTRATION CASE:</strong> All identifiers, files, domains, and intelligence
            records inside {inv.investigation_code} are fictional test fixtures.
          </span>
          <Badge label="DEMONSTRATION" />
        </div>
      )}

      {actionMsg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200 flex items-center justify-between">
          <span>{actionMsg}</span>
          <button onClick={() => setActionMsg(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Case Header */}
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5 max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-sky-500/15 text-sky-600 dark:text-sky-300">
                {inv.investigation_code}
              </span>
              <Badge label={inv.status} />
              <Badge label={inv.priority} />
              <span className="text-xs text-slate-500">{inv.category}</span>
            </div>
            <h1 className="text-xl font-bold">{inv.title}</h1>
            <p className="text-sm text-slate-600 dark:text-slate-300">{inv.description}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {canWrite && (
              <>
                <button
                  onClick={() => void handleGenerateReport('PDF')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
                >
                  <FileText className="w-3.5 h-3.5" />
                  Export PDF Report
                </button>
                <button
                  onClick={() => void handleGenerateReport('CSV')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                >
                  <Download className="w-3.5 h-3.5" />
                  Export CSV
                </button>
              </>
            )}
          </div>
        </div>

        {/* Summary KPI Strip */}
        <div className="mt-4 pt-4 border-t border-slate-200 dark:border-slate-800 grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div>
            <span className="text-slate-500">Lead Investigator</span>
            <div className="font-semibold mt-0.5">{inv.lead_investigator?.full_name || 'Unassigned'}</div>
          </div>
          <div>
            <span className="text-slate-500">Evidence Records</span>
            <div className="font-semibold mt-0.5">{workspace.evidence.length}</div>
          </div>
          <div>
            <span className="text-slate-500">Forensic Exams / Findings</span>
            <div className="font-semibold mt-0.5">
              {workspace.forensic_examinations.length} / {workspace.forensic_findings.length}
            </div>
          </div>
          <div>
            <span className="text-slate-500">OSINT Tasks / Findings</span>
            <div className="font-semibold mt-0.5">
              {workspace.osint_tasks.length} / {workspace.osint_findings.length}
            </div>
          </div>
          <div>
            <span className="text-slate-500">Completion Progress</span>
            <div className="font-semibold mt-0.5">{inv.progress_percent}%</div>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 border-b border-slate-200 dark:border-slate-800">
        {[
          { key: 'overview', label: 'Overview' },
          { key: 'forensics', label: `Evidence (${workspace.evidence.length})` },
          { key: 'forensiclens', label: 'ForensicLens' },
          { key: 'osint', label: `OSINT Research (${workspace.osint_findings.length})` },
          { key: 'entities', label: `Extracted Entities (${entities.length})` },
          { key: 'intelligence', label: `TOI Intelligence (${relationships.length})` },
          { key: 'graph', label: 'Relationship Graph' },
          { key: 'intel_timeline', label: `Intelligence Timeline (${intelTimeline.length})` },
          {
            key: 'review_queue',
            label: `Review Queue (${relationships.filter((r) => r.review_status === 'Unresolved').length})`,
          },
          { key: 'notes', label: `Notes (${inv.notes.length})` },
          { key: 'reports', label: `Reports (${workspace.reports.length})` },
          { key: 'timeline', label: `Activity & Audit (${workspace.timeline.length})` },
        ].map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key as typeof tab)}
            className={`px-4 py-2 text-xs font-semibold border-b-2 transition-colors ${
              tab === t.key
                ? 'border-sky-500 text-sky-600 dark:text-sky-400'
                : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {tab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
            <h2 className="text-sm font-semibold">Case Lifecycle, Summary &amp; Conclusions</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium mb-1">Investigation Status</label>
                <select
                  disabled={!canWrite}
                  value={statusDraft}
                  onChange={(e) => setStatusDraft(e.target.value)}
                  className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
                >
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Progress ({progressDraft}%)</label>
                <input
                  type="range"
                  min={0}
                  max={100}
                  disabled={!canWrite}
                  value={progressDraft}
                  onChange={(e) => setProgressDraft(Number(e.target.value))}
                  className="w-full mt-2"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Executive Summary</label>
              <textarea
                rows={3}
                disabled={!canWrite}
                value={summaryDraft}
                onChange={(e) => setSummaryDraft(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">
                Verified Investigator Conclusions (Distinct from Unverified OSINT)
              </label>
              <textarea
                rows={3}
                disabled={!canWrite}
                value={conclusionDraft}
                onChange={(e) => setConclusionDraft(e.target.value)}
                placeholder="Document verified findings and analytical conclusions..."
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>

            {canWrite && (
              <div className="flex justify-end">
                <button
                  onClick={() => void saveOverview()}
                  className="px-4 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
                >
                  Save Investigation Details
                </button>
              </div>
            )}
          </div>

          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Assigned Personnel</h2>
              {isAdminOrInvestigator && (
                <button
                  onClick={() => setAssignOpen(true)}
                  className="inline-flex items-center gap-1 text-xs text-sky-600 dark:text-sky-400 hover:underline"
                >
                  <UserPlus className="w-3.5 h-3.5" />
                  Assign
                </button>
              )}
            </div>
            <div className="space-y-2.5">
              {inv.assignments.map((a) => (
                <div
                  key={a.id}
                  className="p-3 rounded-md border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="text-sm font-medium">{a.user.full_name}</div>
                    <div className="text-xs text-slate-500">
                      {a.assignment_role} • {a.user.department}
                    </div>
                  </div>
                  <Badge label={a.user.role_name} />
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'forensics' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Registered Forensic Evidence &amp; Examinations</h2>
            {canWrite && (
              <button
                onClick={() => setUploadOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
              >
                <Plus className="w-3.5 h-3.5" />
                Register Evidence
              </button>
            )}
          </div>

          {workspace.evidence.length === 0 ? (
            <EmptyState
              title="No evidence registered"
              description="Register digital evidence files (.pdf, .txt, .csv, .json, .png, .jpg) to compute SHA-256 baselines and begin forensic examination."
            />
          ) : (
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="text-left px-4 py-2.5">Code</th>
                    <th className="text-left px-4 py-2.5">File</th>
                    <th className="text-left px-4 py-2.5">SHA-256</th>
                    <th className="text-left px-4 py-2.5">Integrity</th>
                    <th className="text-left px-4 py-2.5">Exam Status</th>
                    <th className="text-right px-4 py-2.5">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {workspace.evidence.map((ev) => (
                    <tr key={ev.id}>
                      <td className="px-4 py-2.5 font-mono text-xs">{ev.evidence_code}</td>
                      <td className="px-4 py-2.5">
                        <div className="font-medium">{ev.original_filename}</div>
                        <div className="text-xs text-slate-500">{ev.category}</div>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                        {ev.sha256_hash.slice(0, 16)}...
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge label={ev.integrity_status} />
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge label={ev.examination_status} />
                      </td>
                      <td className="px-4 py-2.5 text-right space-x-2 whitespace-nowrap">
                        {canWrite && (
                          <button
                            onClick={() => void handleVerifyIntegrity(ev.id)}
                            className="px-2.5 py-1 rounded border border-emerald-500/40 text-emerald-600 dark:text-emerald-300 text-xs hover:bg-emerald-500/10"
                          >
                            Verify SHA-256
                          </button>
                        )}
                        <Link
                          to={`/forensics/examinations/${ev.id}`}
                          className="px-2.5 py-1 rounded bg-slate-800 text-white dark:bg-slate-700 text-xs hover:bg-slate-700"
                        >
                          Examine
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {workspace.forensic_findings.length > 0 && (
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2.5">
              <h3 className="text-sm font-semibold">Forensic Findings (Automated Extractions vs. Investigator Observations)</h3>
              {workspace.forensic_findings.map((ff) => (
                <div
                  key={ff.id}
                  className="p-3 rounded-md border border-slate-200 dark:border-slate-800 flex flex-wrap items-start justify-between gap-2"
                >
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-semibold">{ff.finding_code}</span>
                      <Badge label={ff.origin_kind} />
                      <Badge label={ff.verification_status} />
                      <Badge label={ff.severity} />
                    </div>
                    <div className="font-medium text-sm mt-1">{ff.title}</div>
                    <div className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">{ff.description}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'osint' && (
        <div className="space-y-4">
          {canWrite && (
            <form
              onSubmit={handleRunOsint}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3"
            >
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-2">
                  <Globe className="w-4 h-4 text-sky-500" />
                  Launch OSINT Research Task for {inv.investigation_code}
                </h2>
                <Link to="/osint/findings" className="text-xs text-sky-600 dark:text-sky-400 hover:underline">
                  Manage &amp; Link All Findings
                </Link>
              </div>
              <div className="flex flex-wrap gap-2">
                <input
                  type="text"
                  required
                  value={osintQuery}
                  onChange={(e) => setOsintQuery(e.target.value)}
                  placeholder="Enter domain, IP indicator, entity name, or search keywords..."
                  className="flex-1 min-w-64 px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
                />
                <button
                  type="submit"
                  className="px-4 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
                >
                  Run Discovery Task
                </button>
              </div>
              <div className="flex flex-wrap gap-3 text-xs">
                {osintSources.map((src) => (
                  <label key={src.source_key} className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={selectedSources.includes(src.source_key)}
                      disabled={!src.is_enabled}
                      onChange={(e) => {
                        setSelectedSources((prev) =>
                          e.target.checked
                            ? [...prev, src.source_key]
                            : prev.filter((k) => k !== src.source_key)
                        )
                      }}
                    />
                    <span className={!src.is_enabled ? 'opacity-50' : ''}>
                      {src.name} {!src.is_live_provider ? '(Demo)' : src.is_enabled ? '(Live)' : '(Live Disabled)'}
                    </span>
                  </label>
                ))}
              </div>
            </form>
          )}

          {workspace.osint_findings.length === 0 ? (
            <EmptyState
              title="No OSINT findings linked yet"
              description="Run an OSINT research task above or add manual findings in the OSINT workspace."
            />
          ) : (
            <div className="space-y-3">
              {workspace.osint_findings.map((f) => (
                <div
                  key={f.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-bold">{f.finding_code}</span>
                      <Badge label={f.origin_type} />
                      <Badge label={f.verification_status} />
                      <Badge label={f.relevance_status} />
                    </div>
                    <span className="text-xs text-slate-400">
                      {new Date(f.collection_timestamp).toLocaleString()}
                    </span>
                  </div>
                  <div className="font-semibold text-sm">{f.title}</div>
                  <p className="text-xs text-slate-600 dark:text-slate-300">{f.retrieved_info}</p>
                  <div className="text-[11px] text-slate-500 flex flex-wrap gap-4">
                    <span>Source: {f.source_name}</span>
                    {f.source_url && <span>URL: {f.source_url}</span>}
                    {f.linked_evidence.length > 0 && (
                      <span className="text-emerald-600 dark:text-emerald-400 font-medium">
                        Linked Evidence: {f.linked_evidence.map((l) => l.evidence_code).join(', ')}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'timeline' && (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Unified Chronological Investigation Timeline</h2>
          <div className="space-y-4 border-l-2 border-slate-200 dark:border-slate-700 pl-4">
            {workspace.timeline.map((ev, idx) => (
              <div key={idx} className="relative">
                <span className="w-2.5 h-2.5 rounded-full bg-sky-500 absolute -left-[21px] top-1.5" />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge label={ev.domain} />
                    <span className="text-sm font-semibold">{ev.title}</span>
                    {ev.epistemic_label && (
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">
                        {ev.epistemic_label}
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-400">{new Date(ev.timestamp).toLocaleString()}</span>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">{ev.description}</p>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  Actor: {ev.actor_name} {ev.reference_code ? `• Ref: ${ev.reference_code}` : ''}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'notes' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          {canWrite && (
            <form
              onSubmit={handleAddNote}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3 h-fit"
            >
              <h2 className="text-sm font-semibold">Add Investigation Note</h2>
              <select
                value={noteType}
                onChange={(e) => setNoteType(e.target.value as typeof noteType)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="GENERAL">General Note</option>
                <option value="ANALYTICAL">Analytical Working Note</option>
                <option value="VERIFICATION">Verification Record</option>
                <option value="CONCLUSION">Formal Conclusion</option>
              </select>
              <textarea
                required
                rows={4}
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                placeholder="Record investigator observations, analytical reasoning, or verified facts..."
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={noteVerified}
                  onChange={(e) => setNoteVerified(e.target.checked)}
                />
                Mark as Verified Fact (appears in Verified Facts section of reports)
              </label>
              <button
                type="submit"
                className="w-full py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
              >
                Append Note
              </button>
            </form>
          )}

          <div className={`${canWrite ? 'lg:col-span-2' : 'lg:col-span-3'} space-y-3`}>
            {inv.notes.length === 0 ? (
              <EmptyState title="No notes yet" description="Investigator notes will appear here." />
            ) : (
              inv.notes.map((n) => (
                <div
                  key={n.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge label={n.note_type} />
                      {n.is_verified_fact && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Verified Fact
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-slate-400">{new Date(n.created_at).toLocaleString()}</span>
                  </div>
                  <p className="mt-2 text-sm text-slate-700 dark:text-slate-200 whitespace-pre-wrap">
                    {n.content}
                  </p>
                  <div className="mt-2 text-xs text-slate-500">Author: {n.author.full_name}</div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === 'reports' && (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          {workspace.reports.length === 0 ? (
            <div className="p-6">
              <EmptyState title="No reports generated" description="Use Export PDF Report or Export CSV above." />
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
                <tr>
                  <th className="text-left px-4 py-2.5">Report Code</th>
                  <th className="text-left px-4 py-2.5">Title</th>
                  <th className="text-left px-4 py-2.5">Format</th>
                  <th className="text-left px-4 py-2.5">SHA-256</th>
                  <th className="text-left px-4 py-2.5">Generated</th>
                  <th className="text-right px-4 py-2.5">Download</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {workspace.reports.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2.5 font-mono text-xs">{r.report_code}</td>
                    <td className="px-4 py-2.5 font-medium">{r.title}</td>
                    <td className="px-4 py-2.5">
                      <Badge label={r.format} />
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                      {r.sha256_hash.slice(0, 16)}...
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">
                      {new Date(r.generated_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        onClick={() =>
                          void downloadFile(
                            `/api/reports/${r.id}/download`,
                            `${r.report_code}.${r.format.toLowerCase()}`
                          )
                        }
                        className="px-2.5 py-1 rounded bg-sky-600 text-white text-xs hover:bg-sky-500"
                      >
                        Download
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === 'forensiclens' && (
        <ForensicLensPanel evidence={workspace.evidence} onUpdated={load} />
      )}

      {tab === 'entities' && (
        <ExtractedEntitiesTab
          investigationId={inv.id}
          entities={entities}
          onRefresh={load}
        />
      )}

      {tab === 'intelligence' && (
        <ToiIntelligenceTab
          investigationId={inv.id}
          relationships={relationships}
          onRefresh={load}
        />
      )}

      {tab === 'graph' && (
        <RelationshipGraphPanel graph={graph} relationships={relationships} />
      )}

      {tab === 'intel_timeline' && (
        <IntelligenceTimelineTab events={intelTimeline} />
      )}

      {tab === 'review_queue' && (
        <ReviewQueueTab relationships={relationships} onRefresh={load} />
      )}

      {/* Assign User Modal */}
      <Modal open={assignOpen} title="Assign Personnel to Investigation" onClose={() => setAssignOpen(false)}>
        <form onSubmit={handleAssign} className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1">User</label>
            <select
              required
              value={assignUserId}
              onChange={(e) => setAssignUserId(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value="">Select user...</option>
              {directory.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({u.role_name})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Case Role</label>
            <input
              type="text"
              value={assignRole}
              onChange={(e) => setAssignRole(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAssignOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Assign
            </button>
          </div>
        </form>
      </Modal>

      {/* Register Evidence Modal */}
      <Modal open={uploadOpen} title="Register Digital Evidence" onClose={() => setUploadOpen(false)}>
        <form onSubmit={handleUploadEvidence} className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1">
              Evidence File (PDF, TXT, CSV, JSON, PNG, JPG)
            </label>
            <input
              type="file"
              required
              accept=".pdf,.txt,.csv,.json,.png,.jpg,.jpeg"
              onChange={(e) => setEvFile(e.target.files?.[0] || null)}
              className="w-full text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Category</label>
            <select
              value={evCategory}
              onChange={(e) => setEvCategory(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value="Document">Document</option>
              <option value="Log / Text">Log / Text</option>
              <option value="Structured Data">Structured Data</option>
              <option value="Image">Image</option>
              <option value="Network Artifact">Network Artifact</option>
              <option value="Other">Other</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Original Source Information</label>
            <input
              type="text"
              required
              value={evSource}
              onChange={(e) => setEvSource(e.target.value)}
              placeholder="e.g. Edge Reverse Proxy Log Export"
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Description</label>
            <textarea
              required
              rows={2}
              value={evDesc}
              onChange={(e) => setEvDesc(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Investigator Remarks</label>
            <input
              type="text"
              value={evRemarks}
              onChange={(e) => setEvRemarks(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setUploadOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Register &amp; Hash Evidence
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
