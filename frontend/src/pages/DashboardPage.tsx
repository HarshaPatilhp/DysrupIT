import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  Briefcase,
  FileCheck2,
  FileText,
  Globe,
  HardDrive,
  Plus,
  ShieldCheck,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import type { DashboardOverviewOut } from '../types'
import { Badge } from '../components/common/Badge'
import { ErrorBanner, LoadingState } from '../components/common/DataState'
import { StatCard } from '../components/common/StatCard'

const COLORS = ['#0284c7', '#10b981', '#6366f1', '#f59e0b', '#e11d48', '#64748b']

export function DashboardPage() {
  const { canWrite } = useAuth()
  const [data, setData] = useState<DashboardOverviewOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.get<DashboardOverviewOut>('/api/dashboard/overview')
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard overview.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  if (loading) return <LoadingState message="Loading TOI command overview..." />
  if (error || !data) return <ErrorBanner message={error || 'No data'} onRetry={() => void load()} />

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            Unified Investigation Command Dashboard
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Live operational metrics across TOI Core, Digital Forensics, and OSINT Intelligence layers.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canWrite && (
            <Link
              to="/investigations"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
            >
              <Plus className="w-3.5 h-3.5" />
              New Investigation
            </Link>
          )}
          <Link
            to="/reports"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
          >
            <FileText className="w-3.5 h-3.5" />
            Reports
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <StatCard
          title="Active Cases"
          value={data.active_investigations}
          subtitle={`${data.total_investigations} total authorized`}
          icon={<Briefcase className="w-5 h-5" />}
          accent="sky"
        />
        <StatCard
          title="Escalated"
          value={data.escalated_investigations}
          subtitle={`${data.closed_investigations} closed`}
          icon={<AlertTriangle className="w-5 h-5" />}
          accent="rose"
        />
        <StatCard
          title="Evidence Integrity"
          value={`${data.integrity_rate_percent}%`}
          subtitle={`${data.verified_integrity_count}/${data.total_evidence} verified`}
          icon={<ShieldCheck className="w-5 h-5" />}
          accent="emerald"
        />
        <StatCard
          title="Pending Forensics"
          value={data.pending_forensic_exams}
          subtitle="Awaiting exam completion"
          icon={<FileCheck2 className="w-5 h-5" />}
          accent="indigo"
        />
        <StatCard
          title="OSINT Verification"
          value={data.osint_pending_verification}
          subtitle={`${data.total_osint_findings} findings / ${data.total_osint_tasks} tasks`}
          icon={<Globe className="w-5 h-5" />}
          accent="amber"
        />
        <StatCard
          title="Reports Generated"
          value={data.total_reports}
          subtitle="PDF & CSV packages"
          icon={<HardDrive className="w-5 h-5" />}
          accent="sky"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <h2 className="text-sm font-semibold mb-3">Investigations by Status</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.investigations_by_status}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0284c7" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <h2 className="text-sm font-semibold mb-3">Evidence by Category</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.evidence_by_category}
                  dataKey="count"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  outerRadius={75}
                  label={({ name, value }) => `${name} (${value})`}
                >
                  {data.evidence_by_category.map((_, idx) => (
                    <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <h2 className="text-sm font-semibold mb-3">OSINT Verification Pipeline</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.osint_by_verification} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#6366f1" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Investigations & Activity */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Investigations</h2>
            <Link to="/investigations" className="text-xs text-sky-600 dark:text-sky-400 hover:underline">
              View all
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-[11px] uppercase text-slate-500">
                <tr>
                  <th className="text-left px-4 py-2.5">Code</th>
                  <th className="text-left px-4 py-2.5">Title</th>
                  <th className="text-left px-4 py-2.5">Priority</th>
                  <th className="text-left px-4 py-2.5">Status</th>
                  <th className="text-left px-4 py-2.5">Evidence / OSINT</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.recent_investigations.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-2.5 font-mono text-xs text-sky-600 dark:text-sky-400">
                      <Link to={`/investigations/${inv.id}`} className="hover:underline">
                        {inv.investigation_code}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <Link to={`/investigations/${inv.id}`} className="font-medium hover:underline">
                        {inv.title}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge label={inv.priority} />
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge label={inv.status} />
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">
                      {inv.evidence_count} evidence • {inv.osint_finding_count} OSINT
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Platform Activity</h2>
            <Link to="/admin/audit-logs" className="text-xs text-sky-600 dark:text-sky-400 hover:underline">
              Audit log
            </Link>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-80 overflow-y-auto">
            {data.recent_activity.map((act) => (
              <div key={act.id} className="px-4 py-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                    {act.action}
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {new Date(act.created_at).toLocaleTimeString()}
                  </span>
                </div>
                <div className="text-slate-500 mt-0.5">
                  @{act.actor} • {act.resource_type} {act.resource_id || ''}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
