import React, { useCallback, useEffect, useState } from 'react'
import { Save } from 'lucide-react'
import { api } from '../api/client'
import type { SystemSettingOut } from '../types'
import { ErrorBanner, LoadingState } from '../components/common/DataState'

export function SettingsPage() {
  const [settings, setSettings] = useState<SystemSettingOut[]>([])
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const rows = await api.get<SystemSettingOut[]>('/api/settings')
      setSettings(rows)
      const map: Record<string, string> = {}
      rows.forEach((r) => {
        map[r.setting_key] = r.setting_value
      })
      setDrafts(map)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load system settings.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const saveSetting = async (key: string) => {
    setMsg(null)
    try {
      await api.patch(`/api/settings/${key}`, { setting_value: drafts[key] ?? '' })
      setMsg(`Saved setting '${key}'.`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update setting.')
    }
  }

  if (loading) return <LoadingState message="Loading system policies..." />
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">System Settings &amp; Security Policies</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Configure evidence upload validation limits, viewer restrictions, and live OSINT provider toggles.
        </p>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200">
          {msg}
        </div>
      )}

      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 divide-y divide-slate-200 dark:divide-slate-800">
        {settings.map((s) => (
          <div key={s.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="max-w-xl">
              <div className="font-mono text-xs font-bold text-sky-600 dark:text-sky-400">
                {s.setting_key}
              </div>
              <div className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">{s.description}</div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                Type: {s.value_type} • Updated {new Date(s.updated_at).toLocaleString()}
              </div>
            </div>
            <div className="flex items-center gap-2 min-w-64">
              {s.value_type === 'boolean' ? (
                <select
                  value={drafts[s.setting_key] || 'false'}
                  onChange={(e) => setDrafts((d) => ({ ...d, [s.setting_key]: e.target.value }))}
                  className="flex-1 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
                >
                  <option value="true">true</option>
                  <option value="false">false</option>
                </select>
              ) : (
                <input
                  type={s.is_sensitive ? 'password' : 'text'}
                  value={drafts[s.setting_key] ?? ''}
                  onChange={(e) => setDrafts((d) => ({ ...d, [s.setting_key]: e.target.value }))}
                  className="flex-1 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm font-mono"
                />
              )}
              <button
                onClick={() => void saveSetting(s.setting_key)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
              >
                <Save className="w-3.5 h-3.5" />
                Save
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
