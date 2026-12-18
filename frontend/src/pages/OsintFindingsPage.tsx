import React, { useCallback, useEffect, useState } from 'react'
import { Download, Link2, Plus, Search } from 'lucide-react'
import { api, downloadFile } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { EvidenceOut, InvestigationListItem, OSINTFindingOut } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'

export function OsintFindingsPage() {
  const { canWrite } = useAuth()
  const [findings, setFindings] = useState<OSINTFindingOut[]>([])
  const [investigations, setInvestigations] = useState<InvestigationListItem[]>([])
  const [evidence, setEvidence] = useState<EvidenceOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const [searchQ, setSearchQ] = useState('')
  const [originFilter, setOriginFilter] = useState('')
  const [verFilter, setVerFilter] = useState('')
  const [relFilter, setRelFilter] = useState('')

  // Manual finding modal
  const [manualOpen, setManualOpen] = useState(false)
  const [mInvId, setMInvId] = useState('')
  const [mSourceName, setMSourceName] = useState('')
  const [mSourceUrl, setMSourceUrl] = useState('')
  const [mTitle, setMTitle] = useState('')
  const [mCategory, setMCategory] = useState('Public Registry / Manual Entry')
  const [mInfo, setMInfo] = useState('')
  const [mNotes, setMNotes] = useState('')

  // Review / Link modal
  const [activeFinding, setActiveFinding] = useState<OSINTFindingOut | null>(null)
  const [revStatus, setRevStatus] = useState<'Unreviewed' | 'Relevant' | 'Irrelevant'>('Relevant')
  const [verStatus, setVerStatus] = useState<'Unverified' | 'Pending Verification' | 'Verified' | 'Disputed'>('Pending Verification')
  const [relNotes, setRelNotes] = useState('')
  const [remarks, setRemarks] = useState('')

  const [linkFinding, setLinkFinding] = useState<OSINTFindingOut | null>(null)
  const [linkEvId, setLinkEvId] = useState('')
  const [linkRationale, setLinkRationale] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (searchQ.trim()) params.set('q', searchQ.trim())
      if (originFilter) params.set('origin_type', originFilter)
      if (verFilter) params.set('verification_status', verFilter)
      if (relFilter) params.set('relevance_status', relFilter)

      const [fnds, invs, evs] = await Promise.all([
        api.get<OSINTFindingOut[]>(`/api/osint/findings?${params.toString()}`),
        api.get<InvestigationListItem[]>('/api/investigations'),
        api.get<EvidenceOut[]>('/api/evidence'),
      ])
      setFindings(fnds)
      setInvestigations(invs)
      setEvidence(evs)
      if (!mInvId && invs.length > 0) setMInvId(String(invs[0].id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load OSINT findings.')
    } finally {
      setLoading(false)
    }
  }, [searchQ, originFilter, verFilter, relFilter, mInvId])

  useEffect(() => {
    void load()
  }, [load])

  const handleManualCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    await api.post('/api/osint/findings/manual', {
      investigation_id: Number(mInvId),
      source_name: mSourceName,
      source_url: mSourceUrl,
      title: mTitle,
      category: mCategory,
      retrieved_info: mInfo,
      relevance_notes: mNotes,
    })
    setManualOpen(false)
    setMSourceName('')
    setMSourceUrl('')
    setMTitle('')
    setMInfo('')
    setMNotes('')
    setMsg('Manual open-source finding recorded.')
    await load()
  }

  const handleSaveReview = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!activeFinding) return
    await api.patch(`/api/osint/findings/${activeFinding.id}`, {
      relevance_status: revStatus,
      verification_status: verStatus,
      relevance_notes: relNotes,
      investigator_remarks: remarks,
    })
    setActiveFinding(null)
    setMsg(`Updated triage & verification status for ${activeFinding.finding_code}.`)
    await load()
  }

  const handleLinkEvidence = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!linkFinding || !linkEvId) return
    await api.post(`/api/osint/findings/${linkFinding.id}/link-evidence`, {
      evidence_id: Number(linkEvId),
      link_rationale: linkRationale,
    })
    setLinkFinding(null)
    setLinkEvId('')
    setLinkRationale('')
    setMsg(`Linked OSINT finding ${linkFinding.finding_code} to evidence item.`)
    await load()
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">OSINT Findings Management</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Review, verify, annotate, export, and cross-link open-source findings to digital evidence records.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => void downloadFile('/api/osint/findings/export?format=csv', 'toi_osint_findings.csv')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
          >
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </button>
          <button
            onClick={() => void downloadFile('/api/osint/findings/export?format=json', 'toi_osint_findings.json')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
          >
            <Download className="w-3.5 h-3.5" />
            Export JSON
          </button>
          {canWrite && (
            <button
              onClick={() => setManualOpen(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
            >
              <Plus className="w-4 h-4" />
              Add Manual Finding
            </button>
          )}
        </div>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200">
          {msg}
        </div>
      )}

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-52">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            placeholder="Search findings, source, query..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-transparent"
          />
        </div>
        <select
          value={originFilter}
          onChange={(e) => setOriginFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Origins</option>
          <option value="DEMONSTRATION">DEMONSTRATION</option>
          <option value="LIVE_PUBLIC_API">LIVE_PUBLIC_API</option>
          <option value="MANUAL_ENTRY">MANUAL_ENTRY</option>
        </select>
        <select
          value={verFilter}
          onChange={(e) => setVerFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Verification</option>
          <option value="Pending Verification">Pending Verification</option>
          <option value="Verified">Verified</option>
          <option value="Unverified">Unverified</option>
          <option value="Disputed">Disputed</option>
        </select>
        <select
          value={relFilter}
          onChange={(e) => setRelFilter(e.target.value)}
          className="px-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Relevance</option>
          <option value="Unreviewed">Unreviewed</option>
          <option value="Relevant">Relevant</option>
          <option value="Irrelevant">Irrelevant</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading OSINT findings..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : findings.length === 0 ? (
        <EmptyState title="No OSINT findings found" description="Execute an OSINT research task or record a manual finding." />
      ) : (
        <div className="space-y-3">
          {findings.map((f) => (
            <div
              key={f.id}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-xs font-bold">{f.finding_code}</span>
                  <span className="font-mono text-xs text-sky-600 dark:text-sky-400">
                    {f.investigation_code}
                  </span>
                  <Badge label={f.origin_type} />
                  <Badge label={f.verification_status} />
                  <Badge label={f.relevance_status} />
                </div>
                {canWrite && (
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => {
                        setActiveFinding(f)
                        setRevStatus(f.relevance_status)
                        setVerStatus(f.verification_status)
                        setRelNotes(f.relevance_notes)
                        setRemarks(f.investigator_remarks)
                      }}
                      className="px-2.5 py-1 rounded bg-sky-600 text-white text-xs hover:bg-sky-500"
                    >
                      Review / Verify
                    </button>
                    <button
                      onClick={() => {
                        setLinkFinding(f)
                        const sameCaseEv = evidence.filter((e) => e.investigation_id === f.investigation_id)
                        setLinkEvId(sameCaseEv[0] ? String(sameCaseEv[0].id) : '')
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 text-xs hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <Link2 className="w-3.5 h-3.5" />
                      Link Evidence
                    </button>
                  </div>
                )}
              </div>

              <div className="text-sm font-semibold">{f.title}</div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{f.retrieved_info}</p>

              <div className="text-[11px] text-slate-500 flex flex-wrap gap-x-5 gap-y-1">
                <span>Source: {f.source_name}</span>
                {f.source_url && <span className="font-mono truncate max-w-md">URL: {f.source_url}</span>}
                <span>Collected: {new Date(f.collection_timestamp).toLocaleString()}</span>
              </div>

              {(f.relevance_notes || f.investigator_remarks) && (
                <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs space-y-1">
                  {f.relevance_notes && <div><strong>Relevance Notes:</strong> {f.relevance_notes}</div>}
                  {f.investigator_remarks && <div><strong>Remarks:</strong> {f.investigator_remarks}</div>}
                </div>
              )}

              {f.linked_evidence.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {f.linked_evidence.map((lnk) => (
                    <span
                      key={lnk.link_id}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-300 text-xs"
                    >
                      <Link2 className="w-3 h-3" />
                      {lnk.evidence_code} ({lnk.original_filename})
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Manual Finding Modal */}
      <Modal open={manualOpen} title="Record Manual Open-Source Finding" onClose={() => setManualOpen(false)}>
        <form onSubmit={handleManualCreate} className="space-y-3.5">
          <div>
            <label className="block text-xs font-medium mb-1">Investigation</label>
            <select
              required
              value={mInvId}
              onChange={(e) => setMInvId(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              {investigations.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.investigation_code} — {i.title}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Public Source Name</label>
              <input
                type="text"
                required
                value={mSourceName}
                onChange={(e) => setMSourceName(e.target.value)}
                placeholder="e.g. Public Corporate Registry"
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Category</label>
              <input
                type="text"
                value={mCategory}
                onChange={(e) => setMCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Source URL</label>
            <input
              type="url"
              value={mSourceUrl}
              onChange={(e) => setMSourceUrl(e.target.value)}
              placeholder="https://..."
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Finding Title</label>
            <input
              type="text"
              required
              value={mTitle}
              onChange={(e) => setMTitle(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Retrieved Open-Source Information</label>
            <textarea
              required
              rows={3}
              value={mInfo}
              onChange={(e) => setMInfo(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Relevance Notes</label>
            <input
              type="text"
              value={mNotes}
              onChange={(e) => setMNotes(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setManualOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Save Manual Finding
            </button>
          </div>
        </form>
      </Modal>

      {/* Review / Verify Modal */}
      <Modal
        open={Boolean(activeFinding)}
        title={`Triage & Verify ${activeFinding?.finding_code || ''}`}
        onClose={() => setActiveFinding(null)}
      >
        <form onSubmit={handleSaveReview} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Relevance</label>
              <select
                value={revStatus}
                onChange={(e) => setRevStatus(e.target.value as typeof revStatus)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="Unreviewed">Unreviewed</option>
                <option value="Relevant">Relevant</option>
                <option value="Irrelevant">Irrelevant</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Verification Status</label>
              <select
                value={verStatus}
                onChange={(e) => setVerStatus(e.target.value as typeof verStatus)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="Unverified">Unverified</option>
                <option value="Pending Verification">Pending Verification</option>
                <option value="Verified">Verified</option>
                <option value="Disputed">Disputed</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Relevance Notes</label>
            <textarea
              rows={2}
              value={relNotes}
              onChange={(e) => setRelNotes(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Investigator Remarks</label>
            <textarea
              rows={2}
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setActiveFinding(null)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Save Assessment
            </button>
          </div>
        </form>
      </Modal>

      {/* Link Evidence Modal */}
      <Modal
        open={Boolean(linkFinding)}
        title={`Link ${linkFinding?.finding_code || ''} to Digital Evidence`}
        onClose={() => setLinkFinding(null)}
      >
        <form onSubmit={handleLinkEvidence} className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1">
              Evidence in {linkFinding?.investigation_code}
            </label>
            <select
              required
              value={linkEvId}
              onChange={(e) => setLinkEvId(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value="">Select evidence record...</option>
              {evidence
                .filter((e) => e.investigation_id === linkFinding?.investigation_id)
                .map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.evidence_code} — {e.original_filename}
                  </option>
                ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Correlation Rationale</label>
            <textarea
              required
              rows={2}
              value={linkRationale}
              onChange={(e) => setLinkRationale(e.target.value)}
              placeholder="Explain how this OSINT finding correlates with the forensic evidence..."
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setLinkFinding(null)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Link Evidence
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
