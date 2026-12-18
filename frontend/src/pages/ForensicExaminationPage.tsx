import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, FileCheck2, Plus, ShieldCheck } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { EvidenceDetailOut, EvidenceOut, ForensicExaminationOut } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'

export function ForensicExaminationPage() {
  const { evidenceId } = useParams<{ evidenceId?: string }>()
  const navigate = useNavigate()
  const { canWrite } = useAuth()

  const [evidenceList, setEvidenceList] = useState<EvidenceOut[]>([])
  const [selectedDetail, setSelectedDetail] = useState<EvidenceDetailOut | null>(null)
  const [exam, setExam] = useState<ForensicExaminationOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const [examStatus, setExamStatus] = useState<'In Progress' | 'Completed' | 'Reviewed'>('Completed')
  const [evStatus, setEvStatus] = useState<'Pending' | 'In Progress' | 'Examined' | 'Verified' | 'Flagged'>('Examined')
  const [methodology, setMethodology] = useState('Safe static format parsing, metadata inspection, and SHA-256 verification')
  const [observations, setObservations] = useState('')
  const [summary, setSummary] = useState('')
  const [runningExam, setRunningExam] = useState(false)

  const [findingModal, setFindingModal] = useState(false)
  const [fTitle, setFTitle] = useState('')
  const [fCategory, setFCategory] = useState('Metadata Artifact')
  const [fSeverity, setFSeverity] = useState<'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'>('MEDIUM')
  const [fOrigin, setFOrigin] = useState<'AUTOMATED_EXTRACTION' | 'INVESTIGATOR_OBSERVATION'>('INVESTIGATOR_OBSERVATION')
  const [fDesc, setFDesc] = useState('')

  const loadListAndSelected = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const list = await api.get<EvidenceOut[]>('/api/evidence')
      setEvidenceList(list)
      const targetId = evidenceId ? Number(evidenceId) : list[0]?.id
      if (targetId) {
        const [detail, exams] = await Promise.all([
          api.get<EvidenceDetailOut>(`/api/evidence/${targetId}`),
          api.get<ForensicExaminationOut[]>(`/api/forensics/examinations?evidence_id=${targetId}`),
        ])
        setSelectedDetail(detail)
        const latest = exams[0] || null
        setExam(latest)
        if (latest) {
          setExamStatus(latest.status as typeof examStatus)
          setMethodology(latest.methodology)
          setObservations(latest.examiner_observations)
          setSummary(latest.summary)
        } else {
          setObservations('')
          setSummary('')
        }
        setEvStatus(detail.examination_status as typeof evStatus)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load forensic workspace.')
    } finally {
      setLoading(false)
    }
  }, [evidenceId])

  useEffect(() => {
    void loadListAndSelected()
  }, [loadListAndSelected])

  const handleRunExamination = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedDetail) return
    setRunningExam(true)
    setMsg(null)
    try {
      const updated = await api.post<ForensicExaminationOut>(
        `/api/forensics/evidence/${selectedDetail.id}/examine`,
        {
          status: examStatus,
          examiner_observations: observations,
          methodology,
          summary,
          examination_status_for_evidence: evStatus,
        }
      )
      setExam(updated)
      setMsg(`Forensic examination ${updated.exam_code} saved and SHA-256 integrity re-verified.`)
      await loadListAndSelected()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Examination failed.')
    } finally {
      setRunningExam(false)
    }
  }

  const handleAddFinding = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!exam) return
    await api.post(`/api/forensics/examinations/${exam.id}/findings`, {
      title: fTitle,
      category: fCategory,
      severity: fSeverity,
      origin_kind: fOrigin,
      verification_status: 'Unverified',
      description: fDesc,
    })
    setFindingModal(false)
    setFTitle('')
    setFDesc('')
    await loadListAndSelected()
  }

  const handleVerifyFinding = async (findingId: number, statusVal: 'Verified' | 'Disputed') => {
    await api.patch(`/api/forensics/findings/${findingId}`, { verification_status: statusVal })
    await loadListAndSelected()
  }

  if (loading) return <LoadingState message="Loading forensic examination workspace..." />
  if (error) return <ErrorBanner message={error} onRetry={() => void loadListAndSelected()} />

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">Forensic Examination Workspace</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Static format inspection, SHA-256 verification, and strict separation of automated metadata vs. investigator observations.
        </p>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200">
          {msg}
        </div>
      )}

      {evidenceList.length === 0 ? (
        <EmptyState title="No evidence registered" description="Register digital evidence first to inspect metadata." />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-4 gap-5">
          {/* Evidence selector rail */}
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2 h-fit">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 px-1">
              Evidence Items ({evidenceList.length})
            </div>
            <div className="space-y-1 max-h-[65vh] overflow-y-auto">
              {evidenceList.map((ev) => {
                const active = selectedDetail?.id === ev.id
                return (
                  <button
                    key={ev.id}
                    onClick={() => navigate(`/forensics/examinations/${ev.id}`)}
                    className={`w-full text-left p-2.5 rounded-md border text-xs transition-colors ${
                      active
                        ? 'border-sky-500 bg-sky-500/10'
                        : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/60'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-mono font-semibold text-sky-600 dark:text-sky-400">
                        {ev.evidence_code}
                      </span>
                      <Badge label={ev.examination_status} />
                    </div>
                    <div className="font-medium truncate mt-1">{ev.original_filename}</div>
                    <div className="text-[11px] text-slate-500">{ev.investigation_code}</div>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Main inspection panel */}
          {selectedDetail && (
            <div className="xl:col-span-3 space-y-5">
              {/* Integrity & Overview Card */}
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold">{selectedDetail.evidence_code}</span>
                      <Badge label={selectedDetail.integrity_status} />
                      <Badge label={selectedDetail.examination_status} />
                    </div>
                    <h2 className="text-lg font-bold mt-1">{selectedDetail.original_filename}</h2>
                  </div>
                  <div className="text-xs text-slate-500">
                    MIME: <span className="font-mono">{selectedDetail.mime_type}</span> • Size:{' '}
                    {selectedDetail.file_size_bytes} bytes
                  </div>
                </div>

                <div className="p-3 rounded-md bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs flex items-center gap-2.5">
                  {selectedDetail.integrity_status === 'Verified' ? (
                    <ShieldCheck className="w-4 h-4 text-emerald-500 shrink-0" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <span className="font-semibold">Registered SHA-256 Baseline: </span>
                    <span className="font-mono break-all">{selectedDetail.sha256_hash}</span>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                  {/* Automatically extracted metadata */}
                  <div className="rounded-md border border-indigo-500/30 bg-indigo-500/5 p-3.5">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                        Automatically Extracted File Metadata
                      </span>
                      <Badge label="AUTOMATED_EXTRACTION" />
                    </div>
                    <pre className="text-[11px] font-mono overflow-x-auto max-h-64 whitespace-pre-wrap text-slate-700 dark:text-slate-200">
                      {JSON.stringify(
                        exam?.extracted_metadata || selectedDetail.file_metadata_json,
                        null,
                        2
                      )}
                    </pre>
                  </div>

                  {/* Automated indicators */}
                  <div className="rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3.5">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-semibold">Automated Pattern Indicators</span>
                      <span className="text-[10px] text-slate-500">Requires Analyst Review</span>
                    </div>
                    {exam ? (
                      <pre className="text-[11px] font-mono overflow-x-auto max-h-64 whitespace-pre-wrap text-slate-700 dark:text-slate-200">
                        {JSON.stringify(exam.automated_indicators, null, 2)}
                      </pre>
                    ) : (
                      <p className="text-xs text-slate-500">
                        Run or save a forensic examination below to execute full automated indicator extraction and record an examination report.
                      </p>
                    )}
                  </div>
                </div>
              </div>

              {/* Structured Examination Form */}
              <form
                onSubmit={handleRunExamination}
                className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold flex items-center gap-2">
                    <FileCheck2 className="w-4 h-4 text-sky-500" />
                    Structured Forensic Examination Report {exam ? `(${exam.exam_code})` : '(New)'}
                  </h3>
                  <Badge label="INVESTIGATOR_OBSERVATION" />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium mb-1">Examination Status</label>
                    <select
                      disabled={!canWrite}
                      value={examStatus}
                      onChange={(e) => setExamStatus(e.target.value as typeof examStatus)}
                      className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
                    >
                      <option value="In Progress">In Progress</option>
                      <option value="Completed">Completed</option>
                      <option value="Reviewed">Reviewed</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium mb-1">Evidence Examination Status</label>
                    <select
                      disabled={!canWrite}
                      value={evStatus}
                      onChange={(e) => setEvStatus(e.target.value as typeof evStatus)}
                      className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
                    >
                      <option value="Pending">Pending</option>
                      <option value="In Progress">In Progress</option>
                      <option value="Examined">Examined</option>
                      <option value="Verified">Verified</option>
                      <option value="Flagged">Flagged</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1">Methodology (Non-destructive Static Analysis)</label>
                  <input
                    type="text"
                    disabled={!canWrite}
                    value={methodology}
                    onChange={(e) => setMethodology(e.target.value)}
                    className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1">Investigator Observations</label>
                  <textarea
                    rows={3}
                    disabled={!canWrite}
                    value={observations}
                    onChange={(e) => setObservations(e.target.value)}
                    placeholder="Record objective analyst observations distinct from raw automated metadata..."
                    className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1">Examination Summary</label>
                  <textarea
                    rows={2}
                    disabled={!canWrite}
                    value={summary}
                    onChange={(e) => setSummary(e.target.value)}
                    className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
                  />
                </div>

                {canWrite && (
                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={runningExam}
                      className="px-4 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
                    >
                      {runningExam ? 'Running Safe Inspection...' : 'Verify Integrity, Extract Metadata & Save Exam'}
                    </button>
                  </div>
                )}
              </form>

              {/* Forensic Findings */}
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold">Recorded Forensic Findings</h3>
                  {canWrite && exam && (
                    <button
                      onClick={() => setFindingModal(true)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-slate-800 dark:bg-slate-700 text-white text-xs hover:bg-slate-700"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Add Finding
                    </button>
                  )}
                </div>
                {!exam || exam.findings.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No forensic findings added yet. Save the examination first, then record specific artifacts or observations.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {exam.findings.map((f) => (
                      <div
                        key={f.id}
                        className="p-3.5 rounded-md border border-slate-200 dark:border-slate-800 flex flex-wrap items-start justify-between gap-3"
                      >
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-mono text-xs font-bold">{f.finding_code}</span>
                            <Badge label={f.origin_kind} />
                            <Badge label={f.verification_status} />
                            <Badge label={f.severity} />
                          </div>
                          <div className="font-semibold text-sm mt-1">{f.title}</div>
                          <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">{f.description}</p>
                        </div>
                        {canWrite && f.verification_status !== 'Verified' && (
                          <button
                            onClick={() => void handleVerifyFinding(f.id, 'Verified')}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-emerald-500/40 text-emerald-600 dark:text-emerald-300 text-xs hover:bg-emerald-500/10"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            Verify
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      <Modal open={findingModal} title="Add Forensic Finding" onClose={() => setFindingModal(false)}>
        <form onSubmit={handleAddFinding} className="space-y-3.5">
          <div>
            <label className="block text-xs font-medium mb-1">Finding Title</label>
            <input
              type="text"
              required
              value={fTitle}
              onChange={(e) => setFTitle(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Origin Kind</label>
              <select
                value={fOrigin}
                onChange={(e) => setFOrigin(e.target.value as typeof fOrigin)}
                className="w-full px-2.5 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              >
                <option value="INVESTIGATOR_OBSERVATION">Investigator Observation</option>
                <option value="AUTOMATED_EXTRACTION">Automated Extraction</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Severity</label>
              <select
                value={fSeverity}
                onChange={(e) => setFSeverity(e.target.value as typeof fSeverity)}
                className="w-full px-2.5 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              >
                <option value="INFO">INFO</option>
                <option value="LOW">LOW</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="HIGH">HIGH</option>
                <option value="CRITICAL">CRITICAL</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Category</label>
              <input
                type="text"
                value={fCategory}
                onChange={(e) => setFCategory(e.target.value)}
                className="w-full px-2.5 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Description</label>
            <textarea
              required
              rows={3}
              value={fDesc}
              onChange={(e) => setFDesc(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setFindingModal(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Save Finding
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
