import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, Lock, Shield, UserCheck } from 'lucide-react'
import { API_BASE } from '../api/client'
import { useAuth } from '../context/AuthContext'

const DEMO_ACCOUNTS = [
  { role: 'ADMIN', username: 'admin', pass: 'AdminPass!2026', desc: 'Full platform governance' },
  { role: 'INVESTIGATOR', username: 'investigator', pass: 'Investigator!2026', desc: 'Cases, evidence & OSINT' },
  { role: 'ANALYST', username: 'analyst', pass: 'Analyst!2026', desc: 'Forensic & OSINT verification' },
  { role: 'VIEWER', username: 'viewer', pass: 'Viewer!2026', desc: 'Read-only assigned cases' },
]

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  // Warm up sleeping Render free-tier backend as soon as the login screen opens
  useEffect(() => {
    fetch(`${API_BASE}/api/health`).catch(() => {})
  }, [])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(username, password)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-100 dark:bg-slate-950 p-4">
      <div className="w-full max-w-4xl grid md:grid-cols-2 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl">
        <div className="p-8 bg-slate-900 text-slate-100 flex flex-col justify-between border-b md:border-b-0 md:border-r border-slate-800">
          <div>
            <div className="flex items-center gap-3 mb-6">
              <div className="w-10 h-10 rounded-lg bg-sky-600 flex items-center justify-center">
                <Shield className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="text-lg font-bold tracking-tight">TOI PLATFORM</div>
                <div className="text-xs text-slate-400">Unified Investigation Intelligence</div>
              </div>
            </div>
            <h1 className="text-xl font-semibold text-white">
              Central Investigation Engine with Digital Forensics &amp; OSINT Layers
            </h1>
            <p className="mt-3 text-xs leading-relaxed text-slate-300">
              Authorised personnel workspace for managing investigations, preserving SHA-256 verified
              digital evidence, conducting static forensic examinations, and correlating lawful open-source intelligence.
            </p>
          </div>

          <div className="mt-8 space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-sky-400">
              Configured Local Accounts (Click to Populate)
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.username}
                  type="button"
                  onClick={() => {
                    setUsername(acc.username)
                    setPassword(acc.pass)
                  }}
                  className="text-left px-3 py-2 rounded-md border border-slate-700/80 bg-slate-800/60 hover:bg-slate-800 transition-colors flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
                      <UserCheck className="w-3.5 h-3.5 text-sky-400" />
                      {acc.username}
                    </div>
                    <div className="text-[11px] text-slate-400">{acc.desc}</div>
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-700 text-sky-300">
                    {acc.role}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="p-8 flex flex-col justify-center">
          <div className="mb-6">
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">Sign In</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Authenticate with your assigned TOI credentials.
            </p>
          </div>

          {error && (
            <div className="mb-4 p-3 rounded-md border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-200 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium mb-1">Username or Email</label>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. investigator"
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm focus:outline-none focus:ring-2 focus:ring-sky-500/40"
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm focus:outline-none focus:ring-2 focus:ring-sky-500/40"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 rounded-md bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors"
            >
              <Lock className="w-4 h-4" />
              {submitting ? 'Authenticating...' : 'Authenticate Session'}
            </button>
          </form>

          <p className="mt-6 text-[11px] text-slate-400 dark:text-slate-500">
            All authentication events and investigative actions are recorded in an immutable audit trail.
          </p>
        </div>
      </div>
    </div>
  )
}
