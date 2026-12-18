import React from 'react'
import { NavLink } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  Briefcase,
  FileCheck2,
  FileText,
  FolderSearch,
  Globe,
  HardDrive,
  LayoutDashboard,
  Link2,
  Settings,
  Shield,
  Users,
  X,
} from 'lucide-react'
import { useAuth } from '../../context/AuthContext'

interface NavGroup {
  label: string
  items: Array<{ to: string; label: string; icon: React.ReactNode; roles?: string[] }>
}

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user } = useAuth()
  const role = user?.role_name || 'VIEWER'

  const groups: NavGroup[] = [
    {
      label: 'TOI Core',
      items: [
        { to: '/', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
        { to: '/investigations', label: 'Investigations', icon: <Briefcase className="w-4 h-4" /> },
      ],
    },
    {
      label: 'Digital Forensics',
      items: [
        { to: '/forensics/evidence', label: 'Evidence Register', icon: <HardDrive className="w-4 h-4" /> },
        { to: '/forensics/examinations', label: 'Examination Workspace', icon: <FileCheck2 className="w-4 h-4" /> },
        { to: '/forensics/custody', label: 'Chain of Custody', icon: <Link2 className="w-4 h-4" /> },
      ],
    },
    {
      label: 'OSINT Intelligence',
      items: [
        { to: '/osint/research', label: 'Research Workspace', icon: <Globe className="w-4 h-4" /> },
        { to: '/osint/findings', label: 'OSINT Findings', icon: <FolderSearch className="w-4 h-4" /> },
      ],
    },
    {
      label: 'Reporting & Research',
      items: [
        { to: '/reports', label: 'Investigation Reports', icon: <FileText className="w-4 h-4" /> },
        { to: '/evaluation', label: 'Research Evaluation', icon: <BarChart3 className="w-4 h-4" /> },
      ],
    },
    {
      label: 'Governance & Admin',
      items: [
        {
          to: '/admin/audit-logs',
          label: 'Audit Logs',
          icon: <Activity className="w-4 h-4" />,
          roles: ['ADMIN', 'INVESTIGATOR', 'ANALYST'],
        },
        {
          to: '/admin/users',
          label: 'User Management',
          icon: <Users className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
        {
          to: '/admin/settings',
          label: 'System Settings',
          icon: <Settings className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
      ],
    },
  ]

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/60 lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 flex flex-col transition-transform duration-200 ${
          open ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-sky-600 text-white flex items-center justify-center">
              <Shield className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-slate-100">
                TOI PLATFORM
              </div>
              <div className="text-[10px] uppercase tracking-widest text-slate-500 dark:text-slate-400">
                Investigation Engine
              </div>
            </div>
          </div>
          <button
            onClick={onClose}
            className="lg:hidden p-1 rounded hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Close sidebar"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {groups.map((group) => {
            const visibleItems = group.items.filter((i) => !i.roles || i.roles.includes(role))
            if (visibleItems.length === 0) return null
            return (
              <div key={group.label}>
                <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  {group.label}
                </div>
                <div className="space-y-0.5">
                  {visibleItems.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/'}
                      onClick={onClose}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 px-2.5 py-2 rounded-md text-sm font-medium transition-colors ${
                          isActive
                            ? 'bg-sky-500/10 text-sky-700 dark:text-sky-300 border-l-2 border-sky-500'
                            : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                        }`
                      }
                    >
                      {item.icon}
                      <span>{item.label}</span>
                    </NavLink>
                  ))}
                </div>
              </div>
            )
          })}
        </nav>

        <div className="p-3 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-500 dark:text-slate-400">
          <div className="font-medium text-slate-700 dark:text-slate-300">Operational Security</div>
          <div>SHA-256 Originals Immutable</div>
        </div>
      </aside>
    </>
  )
}
