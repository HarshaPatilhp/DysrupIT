import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, FileCheck2, HardDrive, Plus, Search, ShieldAlert, ShieldCheck } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, downloadFile } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { EvidenceOut, ForensicDashboardOut, InvestigationListItem } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'
import { StatCard } from '../components/common/StatCard'

export function ForensicEvidencePage() {
  const { canWrite } = useAuth()
  const [dashboard, setDashboard] = useState<ForensicDashboardOut | null>(null)
  const [evidence, setEvidence] = useState<EvidenceOut[]>([])
  const [investigations, setInvestigations] = useState<InvestigationListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [searchQ, setSearchQ] = useState('')
  const [catFilter, setCatFilter] = useState('')
  const [examFilter, setExamFilter] = useState('')

  const [uploadOpen, setUploadOpen] = useState(false)
  const [invId, setInvId] = useState('')
  const [category, setCategory] = useState('Document')
  const [sourceInfo, setSourceInfo] = useState('')
  const [description, setDescription] = useState('')
  const [collectionDate, setCollectionDate] = useState('')
  const [remarks, setRemarks] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [uploadErr, setUploadErr] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (searchQ.trim()) params.set('q', searchQ.trim())
      if (catFilter) params.set('category', catFilter)
      if (examFilter) params.set('examination_status', examFilter)
      const [dash, evs, invs] = await Promise.all([
        api.get<ForensicDashboardOut>('/api/forensics/dashboard'),
        api.get<EvidenceOut[]>(`/api/evidence?${params.toString()}`),
        api.get<InvestigationListItem[]>('/api/investigations'),
      ])
      setDashboard(dash)
      setEvidence(evs)
      setInvestigations(invs)
      if (!invId && invs.length > 0) setInvId(String(invs[0].id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load forensic register.')
    } finally {
      setLoading(false)
    }
  }, [searchQ, catFilter, examFilter, invId])

  useEffect(() => {
    void load()
  }, [load])

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file || !invId) return
    setUploadErr(null)
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('investigation_id', invId)
      fd.append('category', category)
      fd.append('source_info', sourceInfo)
      fd.append('description', description)
      if (collectionDate) fd.append('collection_date', new Date(collectionDate).toISOString())
      fd.append('remarks', remarks)
      fd.append('file', file)
      const created = await api.post<EvidenceOut>('/api/evidence', fd)
      setUploadOpen(false)
      setFile(null)
      setDescription('')
      setSourceInfo('')
      setRemarks('')
      setFeedback(`Evidence ${created.evidence_code} registered. SHA-256: ${created.sha256_hash}`)
      await load()
    } catch (err) {
      setUploadErr(err instanceof Error ? err.message : 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  const handleVerify = async (ev: EvidenceOut) => {
    try {
      const res = await api.post<{ verification_status: string; actual_sha256: string | null }>(
        `/api/evidence/${ev.id}/verify-integrity`
      )
      setFeedback(
        `${ev.evidence_code} integrity check: ${res.verification_status} (${res.actual_sha256?.slice(0, 18) || 'MISSING'}...)`
      )
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Integrity verification failed.')
    }
  }

  const handleDownload = async (ev: EvidenceOut) => {
    try {
      await downloadFile(`/api/evidence/${ev.id}/download`, ev.original_filename)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evidence download restricted or failed.')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Digital Forensic Evidence &amp; Dashboard</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Immutable evidence preservation, SHA-256 integrity verification, and forensic intake monitoring.
          </p>
        </div>
        {canWrite && (
          <button
            onClick={() => setUploadOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
          >
            <Plus className="w-4 h-4" />
            Register Evidence
          </button>
        )}
      </div>

      {feedback && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200 flex items-center justify-between">
          <span className="font-mono">{feedback}</span>
          <button onClick={() => setFeedback(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}

      {dashboard && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <StatCard
              title="Total Evidence"
              value={dashboard.total_evidence}
              subtitle={`${dashboard.active_investigation_evidence_count} in active cases`}
              icon={<HardDrive className="w-5 h-5" />}
              accent="sky"
            />
            <StatCard
              title="Verified Integrity"
              value={dashboard.verified_integrity_count}
              subtitle="SHA-256 baseline match"
              icon={<ShieldCheck className="w-5 h-5" />}
              accent="emerald"
            />
            <StatCard
              title="Pending Exams"
              value={dashboard.pending_examinations}
              subtitle="Awaiting completion"
              icon={<FileCheck2 className="w-5 h-5" />}
              accent="amber"
            />
            <StatCard
              title="Integrity Alerts"
              value={dashboard.mismatch_or_missing_count}
              subtitle="Mismatch or missing"
              icon={<ShieldAlert className="w-5 h-5" />}
              accent="rose"
            />
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
              <div className="text-[11px] font-semibold uppercase text-slate-500 mb-1">
                By Category
              </div>
              <div className="h-24">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.by_category}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="name" tick={{ fontSize: 9 }} />
                    <YAxis allowDecimals={false} hide />
                    <Tooltip />
                    <Bar dataKey="count" fill="#0284c7" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}

      {/* Search & Filters */}
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-56">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            placeholder="Search EVD code, filename, or SHA-256 hash..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-transparent"
          />
        </div>
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Categories</option>
          <option value="Document">Document</option>
          <option value="Log / Text">Log / Text</option>
          <option value="Structured Data">Structured Data</option>
          <option value="Image">Image</option>
          <option value="Network Artifact">Network Artifact</option>
        </select>
        <select
          value={examFilter}
          onChange={(e) => setExamFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Exam Statuses</option>
          <option value="Pending">Pending</option>
          <option value="In Progress">In Progress</option>
          <option value="Examined">Examined</option>
          <option value="Verified">Verified</option>
          <option value="Flagged">Flagged</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading evidence register..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : evidence.length === 0 ? (
        <EmptyState
          title="No evidence records match"
          description="Register a supported evidence file (.pdf, .txt, .csv, .json, .png, .jpg) to begin."
        />
      ) : (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
              <tr>
                <th className="text-left px-4 py-3">Evidence ID</th>
                <th className="text-left px-4 py-3">File &amp; Source</th>
                <th className="text-left px-4 py-3">Case</th>
                <th className="text-left px-4 py-3">SHA-256</th>
                <th className="text-left px-4 py-3">Integrity</th>
                <th className="text-left px-4 py-3">Exam Status</th>
                <th className="text-left px-4 py-3">Custodian</th>
                <th className="text-right px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {evidence.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-mono text-xs whitespace-nowrap">{ev.evidence_code}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{ev.original_filename}</div>
                    <div className="text-xs text-slate-500">
                      {ev.category} • {(ev.file_size_bytes / 1024).toFixed(1)} KB • {ev.source_info}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs font-mono">
                    <Link to={`/investigations/${ev.investigation_id}`} className="text-sky-600 dark:text-sky-400 hover:underline">
                      {ev.investigation_code}
                    </Link>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-500" title={ev.sha256_hash}>
                    {ev.sha256_hash.slice(0, 14)}...
                  </td>
                  <td className="px-4 py-3">
                    <Badge label={ev.integrity_status} />
                  </td>
                  <td className="px-4 py-3">
                    <Badge label={ev.examination_status} />
                  </td>
                  <td className="px-4 py-3 text-xs">{ev.current_custodian.full_name}</td>
                  <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                    {canWrite && (
                      <button
                        onClick={() => void handleVerify(ev)}
                        className="px-2 py-1 rounded border border-emerald-500/40 text-emerald-600 dark:text-emerald-300 text-xs hover:bg-emerald-500/10"
                      >
                        Verify
                      </button>
                    )}
                    <Link
                      to={`/forensics/examinations/${ev.id}`}
                      className="px-2 py-1 rounded bg-sky-600 text-white text-xs hover:bg-sky-500"
                    >
                      Examine
                    </Link>
                    <button
                      onClick={() => void handleDownload(ev)}
                      className="p-1 rounded border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 inline-flex align-middle"
                      title="Download Original"
                    >
                      <Download className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={uploadOpen} title="Register Digital Forensic Evidence" onClose={() => setUploadOpen(false)}>
        <form onSubmit={handleUpload} className="space-y-3.5">
          {uploadErr && (
            <div className="p-2.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-300 text-xs">{uploadErr}</div>
          )}
          <div>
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
            <label className="block text-xs font-medium mb-1">
              File (.pdf, .txt, .csv, .json, .png, .jpg — validated, never executed)
            </label>
            <input
              type="file"
              required
              accept=".pdf,.txt,.csv,.json,.png,.jpg,.jpeg"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full text-xs"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="Document">Document</option>
                <option value="Log / Text">Log / Text</option>
                <option value="Structured Data">Structured Data</option>
                <option value="Image">Image</option>
                <option value="Network Artifact">Network Artifact</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Collection Date (Optional)</label>
              <input
                type="datetime-local"
                value={collectionDate}
                onChange={(e) => setCollectionDate(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Original Source Info</label>
            <input
              type="text"
              required
              value={sourceInfo}
              onChange={(e) => setSourceInfo(e.target.value)}
              placeholder="e.g. Corporate Mail Archive / Edge Proxy"
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Evidence Description</label>
            <textarea
              required
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Investigator Remarks</label>
            <input
              type="text"
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setUploadOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button
              type="submit"
              disabled={uploading}
              className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white hover:bg-sky-500"
            >
              {uploading ? 'Hashing & Storing...' : 'Register Evidence'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
