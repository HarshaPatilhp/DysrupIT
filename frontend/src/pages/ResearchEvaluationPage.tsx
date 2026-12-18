import React, { useCallback, useEffect, useState } from 'react'
import { BarChart3, Play } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { EvaluationRunOut } from '../types'
import { Badge } from '../components/common/Badge'
import { EmptyState, ErrorBanner, LoadingState } from '../components/common/DataState'

export function ResearchEvaluationPage() {
  const { canWrite } = useAuth()
  const [runs, setRuns] = useState<EvaluationRunOut[]>([])
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.get<EvaluationRunOut[]>('/api/evaluation/runs')
      setRuns(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load evaluation runs.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const handleRun = async () => {
    setRunning(true)
    setError(null)
    try {
      await api.post('/api/evaluation/run')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evaluation run failed.')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-sky-500" />
            Research Evaluation Framework
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Executes controlled synthetic ground-truth tests (text rewriting, image cropping, JPEG recompression, duplicate detection) and reports actual measured metrics.
          </p>
        </div>
        {canWrite && (
          <button
            onClick={() => void handleRun()}
            disabled={running}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
          >
            <Play className="w-3.5 h-3.5" />
            {running ? 'Running Benchmarks...' : 'Run Ground-Truth Benchmark'}
          </button>
        )}
      </div>

      {loading ? (
        <LoadingState message="Loading evaluation runs..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : runs.length === 0 ? (
        <EmptyState
          title="No evaluation runs recorded yet"
          description="Click 'Run Ground-Truth Benchmark' to measure ForensicLens, TOI Intelligence Correlation, and OSINT duplicate detection performance."
        />
      ) : (
        <div className="space-y-4">
          {runs.map((run) => (
            <div
              key={run.id}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-sky-600 dark:text-sky-400">
                      {run.run_code}
                    </span>
                    <span className="text-xs text-slate-500">{run.total_duration_ms} ms total</span>
                  </div>
                  <h2 className="text-sm font-bold mt-0.5">{run.dataset_name}</h2>
                  <p className="text-xs text-slate-500">{run.description}</p>
                </div>
                <span className="text-xs text-slate-400">{new Date(run.created_at).toLocaleString()}</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {run.metrics.map((m) => (
                  <div
                    key={m.id}
                    className="p-3 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <Badge label={m.domain} />
                      <span className="text-[10px] font-mono text-slate-400">{m.unit}</span>
                    </div>
                    <div className="text-lg font-bold mt-1.5 font-mono">{m.metric_value}</div>
                    <div className="text-xs font-medium text-slate-700 dark:text-slate-300 mt-0.5">
                      {m.metric_name}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
