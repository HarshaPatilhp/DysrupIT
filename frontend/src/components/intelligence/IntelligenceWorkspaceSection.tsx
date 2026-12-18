import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Cpu, GitBranch, Search } from 'lucide-react'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import type {
  CandidateRelationshipOut,
  ExtractedEntityOut,
  IntelligenceTimelineEventOut,
} from '../../types'
import { Badge } from '../common/Badge'
import { EmptyState } from '../common/DataState'

export function ExtractedEntitiesTab({
  investigationId,
  entities,
  onRefresh,
}: {
  investigationId: number
  entities: ExtractedEntityOut[]
  onRefresh: () => Promise<void>
}) {
  const { canWrite } = useAuth()
  const [filterType, setFilterType] = useState('')
  const [running, setRunning] = useState(false)

  const handleExtract = async () => {
    setRunning(true)
    try {
      await api.post(`/api/intelligence/entities/extract/${investigationId}`)
      await onRefresh()
    } finally {
      setRunning(false)
    }
  }

  const visible = filterType ? entities.filter((e) => e.entity_type === filterType) : entities
  const types = Array.from(new Set(entities.map((e) => e.entity_type))).sort()

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold">Extracted &amp; Normalised Candidate Entities ({visible.length})</h2>
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="px-2.5 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
          >
            <option value="">All Entity Types</option>
            {types.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        {canWrite && (
          <button
            disabled={running}
            onClick={() => void handleExtract()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
          >
            <Search className="w-3.5 h-3.5" />
            {running ? 'Extracting...' : 'Run Entity Extraction'}
          </button>
        )}
      </div>

      {visible.length === 0 ? (
        <EmptyState
          title="No candidate entities extracted"
          description="Click 'Run Entity Extraction' to extract and normalise dates, locations, organisations, domains, IPs, and reference IDs."
        />
      ) : (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
              <tr>
                <th className="text-left px-4 py-2.5">Code</th>
                <th className="text-left px-4 py-2.5">Type</th>
                <th className="text-left px-4 py-2.5">Original Value</th>
                <th className="text-left px-4 py-2.5">Normalised Value</th>
                <th className="text-left px-4 py-2.5">Source Provenance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {visible.map((ent) => (
                <tr key={ent.id}>
                  <td className="px-4 py-2.5 font-mono">{ent.entity_code}</td>
                  <td className="px-4 py-2.5">
                    <Badge label={ent.entity_type} />
                  </td>
                  <td className="px-4 py-2.5 font-mono">{ent.original_value}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-sky-600 dark:text-sky-400">
                    {ent.normalised_value}{' '}
                    {ent.is_uncertain_date && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-600">
                        Uncertain Date
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 space-y-0.5">
                    {ent.occurrences.map((o) => (
                      <div key={o.id} className="text-slate-500">
                        <span className="font-mono font-semibold text-slate-700 dark:text-slate-300">
                          {o.source_record_code}
                        </span>{' '}
                        ({o.source_location})
                      </div>
                    ))}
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

export function ToiIntelligenceTab({
  investigationId,
  relationships,
  onRefresh,
}: {
  investigationId: number
  relationships: CandidateRelationshipOut[]
  onRefresh: () => Promise<void>
}) {
  const { canWrite } = useAuth()
  const [running, setRunning] = useState(false)

  const handleRunCorrelation = async () => {
    setRunning(true)
    try {
      await api.post(`/api/intelligence/matching/${investigationId}`)
      await onRefresh()
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-indigo-400/40 bg-indigo-500/5 px-4 py-2.5 text-xs text-indigo-800 dark:text-indigo-200 flex flex-wrap items-center justify-between gap-2">
        <span>
          <strong>TOI INTELLIGENCE NOTICE:</strong> Candidate relationships are explainable investigative leads
          generated from identifier, text, visual, and temporal signals. They are NOT proof of identity, guilt, or criminal activity.
        </span>
        {canWrite && (
          <button
            disabled={running}
            onClick={() => void handleRunCorrelation()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
          >
            <Cpu className="w-3.5 h-3.5" />
            {running ? 'Correlating...' : 'Run Multimodal Correlation'}
          </button>
        )}
      </div>

      {relationships.length === 0 ? (
        <EmptyState
          title="No candidate relationships generated yet"
          description="Click 'Run Multimodal Correlation' to compare forensic evidence and OSINT findings."
        />
      ) : (
        <div className="space-y-3">
          {relationships.map((rel) => (
            <div
              key={rel.id}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-xs font-bold">{rel.relationship_code}</span>
                  <Badge label={rel.relationship_type} />
                  <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono text-xs">
                    Similarity: {rel.similarity_score.toFixed(3)}
                  </span>
                  <Badge label={rel.review_status} />
                </div>
                <span className="text-[11px] text-slate-400">{rel.scoring_methodology}</span>
              </div>

              <div className="text-sm font-semibold flex items-center gap-2 flex-wrap">
                <Link
                  to={rel.source_type === 'EVIDENCE' ? `/forensics/examinations/${rel.source_id}` : '/osint/findings'}
                  className="text-sky-600 dark:text-sky-400 hover:underline font-mono text-xs"
                >
                  {rel.source_code} ({rel.source_label})
                </Link>
                <GitBranch className="w-3.5 h-3.5 text-slate-400" />
                <Link
                  to={rel.target_type === 'EVIDENCE' ? `/forensics/examinations/${rel.target_id}` : '/osint/findings'}
                  className="text-sky-600 dark:text-sky-400 hover:underline font-mono text-xs"
                >
                  {rel.target_code} ({rel.target_label})
                </Link>
              </div>

              <p className="text-xs text-slate-600 dark:text-slate-300">{rel.explanation}</p>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="font-semibold">Supporting Signals ({rel.signals.length}):</div>
                  {rel.signals.map((s) => (
                    <div key={s.id} className="text-slate-600 dark:text-slate-300">
                      • <strong>{s.signal_name}</strong> ({s.signal_score.toFixed(2)}): {s.evidence_detail}
                    </div>
                  ))}
                </div>
                {rel.contradictory_info.length > 0 && (
                  <div className="p-2.5 rounded bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 space-y-1">
                    <div className="font-semibold flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      Contradictory / Cautionary Information:
                    </div>
                    {rel.contradictory_info.map((c, idx) => (
                      <div key={idx}>• {c}</div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function IntelligenceTimelineTab({
  events,
}: {
  events: IntelligenceTimelineEventOut[]
}) {
  const [catFilter, setCatFilter] = useState('')
  const visible = catFilter ? events.filter((e) => e.category === catFilter) : events
  const categories = Array.from(new Set(events.map((e) => e.category))).sort()

  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">Chronological Intelligence Timeline ({visible.length})</h2>
          <p className="text-xs text-slate-500">
            Strictly separates Collection Timestamps, Publication Timestamps, and Extracted Event Dates.
          </p>
        </div>
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="px-2.5 py-1.5 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      {visible.length === 0 ? (
        <EmptyState title="No intelligence timeline events" description="Add evidence, OSINT, or run correlation." />
      ) : (
        <div className="space-y-3.5 border-l-2 border-slate-200 dark:border-slate-700 pl-4">
          {visible.map((ev, i) => (
            <div key={i} className="relative">
              <span
                className={`w-2.5 h-2.5 rounded-full absolute -left-[21px] top-1.5 ${
                  ev.has_contradiction ? 'bg-rose-500' : ev.is_uncertain_date ? 'bg-amber-500' : 'bg-sky-500'
                }`}
              />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <Badge label={ev.category} />
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                    {ev.date_kind}
                  </span>
                  {ev.is_uncertain_date && <Badge label="UNCERTAIN_DATE" />}
                  {ev.has_contradiction && <Badge label="CONTRADICTION_FLAG" />}
                  <Link to={ev.link_path} className="text-xs font-semibold hover:underline">
                    {ev.title}
                  </Link>
                </div>
                <span className="text-xs text-slate-400">{new Date(ev.timestamp).toLocaleString()}</span>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">{ev.description}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function ReviewQueueTab({
  relationships,
  onRefresh,
}: {
  relationships: CandidateRelationshipOut[]
  onRefresh: () => Promise<void>
}) {
  const { canWrite } = useAuth()
  const [remarksMap, setRemarksMap] = useState<Record<number, string>>({})
  const [contradictionChecked, setContradictionChecked] = useState<Record<number, boolean>>({})
  const [savingId, setSavingId] = useState<number | null>(null)

  const submitDecision = async (
    relId: number,
    decision:
      | 'Confirmed for investigative relevance'
      | 'Rejected'
      | 'Unresolved'
      | 'Requires further examination'
  ) => {
    setSavingId(relId)
    try {
      await api.post(`/api/intelligence/reviews/${relId}`, {
        decision,
        remarks: remarksMap[relId] || '',
        contradiction_reviewed: Boolean(contradictionChecked[relId]),
      })
      await onRefresh()
    } finally {
      setSavingId(null)
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-400/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200">
        <strong>HUMAN REVIEW GOVERNANCE:</strong> Confirming a candidate relationship means it is relevant for further investigation—never an automated determination of guilt, identity, or criminal activity.
      </div>

      {relationships.length === 0 ? (
        <EmptyState title="Review queue is empty" description="Run TOI Intelligence correlation to populate candidate leads." />
      ) : (
        <div className="space-y-3">
          {relationships.map((rel) => (
            <div
              key={rel.id}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-xs font-bold">{rel.relationship_code}</span>
                  <span className="text-xs font-semibold">
                    {rel.source_code} &harr; {rel.target_code}
                  </span>
                  <Badge label={rel.review_status} />
                </div>
                <span className="text-xs font-mono text-slate-500">Score: {rel.similarity_score.toFixed(3)}</span>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{rel.explanation}</p>

              {rel.contradictory_info.length > 0 && (
                <div className="p-2 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300">
                  <strong>Contradictory Info:</strong> {rel.contradictory_info.join('; ')}
                </div>
              )}

              {canWrite && (
                <div className="space-y-2 pt-1 border-t border-slate-100 dark:border-slate-800">
                  <input
                    type="text"
                    value={remarksMap[rel.id] ?? ''}
                    onChange={(e) => setRemarksMap((m) => ({ ...m, [rel.id]: e.target.value }))}
                    placeholder="Reviewer remarks (rationale for decision)..."
                    className="w-full px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
                  />
                  {rel.has_contradiction && (
                    <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                      <input
                        type="checkbox"
                        checked={Boolean(contradictionChecked[rel.id])}
                        onChange={(e) =>
                          setContradictionChecked((c) => ({ ...c, [rel.id]: e.target.checked }))
                        }
                      />
                      I have reviewed the contradictory / cautionary information above.
                    </label>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <button
                      disabled={savingId === rel.id}
                      onClick={() => void submitDecision(rel.id, 'Confirmed for investigative relevance')}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Confirm Relevance
                    </button>
                    <button
                      disabled={savingId === rel.id}
                      onClick={() => void submitDecision(rel.id, 'Requires further examination')}
                      className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-500 text-white text-xs"
                    >
                      Requires Further Exam
                    </button>
                    <button
                      disabled={savingId === rel.id}
                      onClick={() => void submitDecision(rel.id, 'Rejected')}
                      className="px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-500 text-white text-xs"
                    >
                      Reject
                    </button>
                    <button
                      disabled={savingId === rel.id}
                      onClick={() => void submitDecision(rel.id, 'Unresolved')}
                      className="px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 text-xs"
                    >
                      Mark Unresolved
                    </button>
                  </div>
                </div>
              )}

              {rel.reviews.length > 0 && (
                <div className="text-[11px] text-slate-500 space-y-1 pt-1">
                  <div className="font-semibold">Review History:</div>
                  {rel.reviews.map((rv) => (
                    <div key={rv.id}>
                      • {rv.decision} (from {rv.previous_status}) by {rv.reviewer_name} at{' '}
                      {new Date(rv.created_at).toLocaleString()} {rv.remarks ? `— "${rv.remarks}"` : ''}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
