import React, { useState } from 'react'
import { Eye, FileText, Film, Image as ImageIcon, ShieldCheck } from 'lucide-react'
import { API_BASE, api, getStoredToken } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import type { EvidenceOut } from '../../types'
import { Badge } from '../common/Badge'

interface ProvenancePayload {
  evidence_code: string
  original_filename: string
  original_sha256: string
  storage_separation: { original_location: string; derived_count: number }
  processing_jobs: Array<{
    id: number
    job_code: string
    job_type: string
    tool_name: string
    tool_version: string
    status: string
    duration_ms: number
    created_at: string
  }>
  derived_artifacts: Array<{
    id: number
    artifact_code: string
    artifact_type: string
    mime_type: string
    sha256_hash: string
    source_reference: string
    perceptual_hash: string | null
    metadata_json: Record<string, unknown>
  }>
}

export function ForensicLensPanel({
  evidence,
  onUpdated,
}: {
  evidence: EvidenceOut[]
  onUpdated: () => Promise<void>
}) {
  const { canWrite } = useAuth()
  const [selectedId, setSelectedId] = useState<number | null>(evidence[0]?.id ?? null)
  const [provenance, setProvenance] = useState<ProvenancePayload | null>(null)
  const [analysisOut, setAnalysisOut] = useState<Record<string, unknown> | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [previewBlobUrl, setPreviewBlobUrl] = useState<string | null>(null)

  const selected = evidence.find((e) => e.id === selectedId) || evidence[0] || null

  const loadProvenance = async (evId: number) => {
    setSelectedId(evId)
    setAnalysisOut(null)
    setPreviewBlobUrl(null)
    try {
      const p = await api.get<ProvenancePayload>(`/api/forensics/evidence/${evId}/provenance`)
      setProvenance(p)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load provenance.')
    }
  }

  const runForensicLens = async (kind: 'image' | 'video' | 'document') => {
    if (!selected) return
    setBusy(true)
    setErr(null)
    try {
      const endpoint =
        kind === 'image'
          ? `/api/forensics/images/${selected.id}/analyze`
          : kind === 'video'
          ? `/api/forensics/videos/${selected.id}/analyze`
          : `/api/forensics/documents/${selected.id}/analyze`
      const res = await api.post<Record<string, unknown>>(endpoint)
      setAnalysisOut(res)
      await loadProvenance(selected.id)
      await onUpdated()
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'ForensicLens analysis failed.')
    } finally {
      setBusy(false)
    }
  }

  const previewArtifact = async (artifactId: number) => {
    const token = getStoredToken()
    const res = await fetch(`${API_BASE}/api/forensics/artifacts/${artifactId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (res.ok) {
      const blob = await res.blob()
      setPreviewBlobUrl(URL.createObjectURL(blob))
    }
  }

  if (!selected) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-xs text-slate-500">
        Register image, video, or document evidence in this case to launch ForensicLens examination.
      </div>
    )
  }

  const ext = selected.file_extension.toLowerCase()
  const isImage = ['.png', '.jpg', '.jpeg'].includes(ext)
  const isVideo = ['.mp4', '.avi', '.mov'].includes(ext)

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-1.5 h-fit">
        <div className="text-xs font-semibold uppercase text-slate-500 px-1">Select Evidence</div>
        {evidence.map((ev) => (
          <button
            key={ev.id}
            onClick={() => void loadProvenance(ev.id)}
            className={`w-full text-left p-2 rounded border text-xs ${
              selected.id === ev.id
                ? 'border-sky-500 bg-sky-500/10'
                : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800'
            }`}
          >
            <div className="font-mono font-bold text-sky-600 dark:text-sky-400">{ev.evidence_code}</div>
            <div className="truncate font-medium">{ev.original_filename}</div>
          </button>
        ))}
      </div>

      <div className="lg:col-span-3 space-y-4">
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-bold">{selected.evidence_code}</span>
                <Badge label={selected.integrity_status} />
                <span className="text-xs text-slate-500">{selected.mime_type}</span>
              </div>
              <h3 className="text-base font-bold mt-1">{selected.original_filename}</h3>
            </div>
            {canWrite && (
              <div className="flex flex-wrap gap-2">
                {isImage && (
                  <button
                    disabled={busy}
                    onClick={() => void runForensicLens('image')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
                  >
                    <ImageIcon className="w-3.5 h-3.5" />
                    Run Image ELA &amp; pHash
                  </button>
                )}
                {isVideo && (
                  <button
                    disabled={busy}
                    onClick={() => void runForensicLens('video')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
                  >
                    <Film className="w-3.5 h-3.5" />
                    Extract Video Keyframes
                  </button>
                )}
                <button
                  disabled={busy}
                  onClick={() => void runForensicLens('document')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium"
                >
                  <FileText className="w-3.5 h-3.5" />
                  Run Text / OCR &amp; Duplicate Check
                </button>
              </div>
            )}
          </div>

          {err && <div className="p-2.5 rounded bg-rose-500/15 text-rose-600 text-xs">{err}</div>}

          <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-500 shrink-0" />
            <span className="font-mono break-all">
              Original Immutable SHA-256: {selected.sha256_hash}
            </span>
          </div>

          {analysisOut && (
            <div className="rounded border border-sky-500/30 bg-sky-500/5 p-3">
              <div className="text-xs font-semibold mb-1">Latest ForensicLens Output (Indicators Only)</div>
              <pre className="text-[11px] font-mono overflow-x-auto max-h-56 whitespace-pre-wrap">
                {JSON.stringify(analysisOut, null, 2)}
              </pre>
            </div>
          )}

          {provenance && (
            <div className="space-y-3 pt-2">
              <div className="text-xs font-semibold">
                Derived Artifacts ({provenance.derived_artifacts.length}) &amp; Processing Provenance ({provenance.processing_jobs.length} jobs)
              </div>
              {provenance.derived_artifacts.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {provenance.derived_artifacts.map((art) => (
                    <div
                      key={art.id}
                      className="p-2.5 rounded border border-slate-200 dark:border-slate-800 text-xs flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="font-mono font-bold">{art.artifact_code}</div>
                        <Badge label={art.artifact_type} />
                        <div className="text-[11px] text-slate-500 truncate mt-0.5">{art.source_reference}</div>
                        {art.perceptual_hash && (
                          <div className="text-[10px] font-mono text-slate-400">pHash: {art.perceptual_hash}</div>
                        )}
                      </div>
                      {art.mime_type.startsWith('image/') && (
                        <button
                          onClick={() => void previewArtifact(art.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <Eye className="w-3 h-3" />
                          View
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
              {previewBlobUrl && (
                <div className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-slate-950">
                  <div className="text-xs text-slate-300 mb-2">Derived Forensic Image Preview (ELA / Keyframe)</div>
                  <img src={previewBlobUrl} alt="Derived forensic artifact" className="max-h-72 rounded border border-slate-800" />
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
