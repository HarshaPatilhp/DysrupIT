import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, KeyRound, LogOut, Menu, Moon, Search, Sun, User as UserIcon } from 'lucide-react'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import type { GlobalSearchHit, NotificationOut } from '../../types'
import { Badge } from '../common/Badge'
import { Modal } from '../common/Modal'

export function Header({ onOpenSidebar }: { onOpenSidebar: () => void }) {
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()

  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<GlobalSearchHit[]>([])
  const [searchOpen, setSearchOpen] = useState(false)
  const searchRef = useRef<HTMLDivElement>(null)

  const [notifications, setNotifications] = useState<NotificationOut[]>([])
  const [notifOpen, setNotifOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [pwdModalOpen, setPwdModalOpen] = useState(false)
  const [curPwd, setCurPwd] = useState('')
  const [newPwd, setNewPwd] = useState('')
  const [pwdMsg, setPwdMsg] = useState<string | null>(null)
  const [pwdErr, setPwdErr] = useState<string | null>(null)

  const loadNotifications = async () => {
    try {
      const data = await api.get<NotificationOut[]>('/api/dashboard/notifications')
      setNotifications(data)
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    void loadNotifications()
  }, [])

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setSearchOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutside)
    return () => document.removeEventListener('mousedown', handleOutside)
  }, [])

  useEffect(() => {
    if (query.trim().length < 2) {
      setHits([])
      return
    }
    const timer = setTimeout(async () => {
      try {
        const res = await api.get<GlobalSearchHit[]>(
          `/api/dashboard/search?q=${encodeURIComponent(query.trim())}`
        )
        setHits(res)
        setSearchOpen(true)
      } catch {
        setHits([])
      }
    }, 220)
    return () => clearTimeout(timer)
  }, [query])

  const unreadCount = notifications.filter((n) => !n.is_read).length

  const markRead = async (n: NotificationOut) => {
    try {
      if (!n.is_read) {
        await api.post(`/api/dashboard/notifications/${n.id}/read`)
        setNotifications((prev) => prev.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)))
      }
      setNotifOpen(false)
      if (n.link_path) navigate(n.link_path)
    } catch {
      // ignore
    }
  }

  const markAllRead = async () => {
    try {
      await api.post('/api/dashboard/notifications/read-all')
      setNotifications((prev) => prev.map((x) => ({ ...x, is_read: true })))
    } catch {
      // ignore
    }
  }

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault()
    setPwdMsg(null)
    setPwdErr(null)
    try {
      await api.post('/api/auth/change-password', {
        current_password: curPwd,
        new_password: newPwd,
      })
      setPwdMsg('Password changed successfully.')
      setCurPwd('')
      setNewPwd('')
    } catch (err) {
      setPwdErr(err instanceof Error ? err.message : 'Failed to change password.')
    }
  }

  return (
    <header className="h-14 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 flex items-center justify-between gap-4 shrink-0">
      <div className="flex items-center gap-3 flex-1 max-w-xl" ref={searchRef}>
        <button
          onClick={onOpenSidebar}
          className="lg:hidden p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
          aria-label="Open menu"
        >
          <Menu className="w-5 h-5" />
        </button>

        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onFocus={() => hits.length > 0 && setSearchOpen(true)}
            placeholder="Global search: case IDs, SHA-256, evidence, OSINT findings..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500/40"
          />
          {searchOpen && query.trim().length >= 2 && (
            <div className="absolute left-0 right-0 mt-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl z-50 max-h-80 overflow-y-auto">
              {hits.length === 0 ? (
                <div className="p-3 text-xs text-slate-500">No matching authorized records found.</div>
              ) : (
                hits.map((h) => (
                  <button
                    key={`${h.entity_type}-${h.id}`}
                    onClick={() => {
                      setSearchOpen(false)
                      setQuery('')
                      navigate(h.link_path)
                    }}
                    className="w-full text-left px-3.5 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 border-b last:border-0 border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-mono text-sky-600 dark:text-sky-400">{h.code}</div>
                      <div className="text-sm font-medium truncate">{h.title}</div>
                      <div className="text-xs text-slate-500 truncate">{h.subtitle}</div>
                    </div>
                    <Badge label={h.entity_type} />
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={toggleTheme}
          className="p-2 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
          title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
        >
          {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        {/* Notifications */}
        <div className="relative">
          <button
            onClick={() => {
              setNotifOpen((o) => !o)
              setProfileOpen(false)
              void loadNotifications()
            }}
            className="relative p-2 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
            title="Notifications"
          >
            <Bell className="w-4 h-4" />
            {unreadCount > 0 && (
              <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-rose-600 text-white text-[10px] font-bold flex items-center justify-center">
                {unreadCount}
              </span>
            )}
          </button>
          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl z-50">
              <div className="px-3.5 py-2.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider">Notifications</span>
                {unreadCount > 0 && (
                  <button
                    onClick={() => void markAllRead()}
                    className="text-xs text-sky-600 dark:text-sky-400 hover:underline"
                  >
                    Mark all read
                  </button>
                )}
              </div>
              <div className="max-h-72 overflow-y-auto">
                {notifications.length === 0 ? (
                  <div className="p-4 text-xs text-slate-500">No notifications yet.</div>
                ) : (
                  notifications.map((n) => (
                    <button
                      key={n.id}
                      onClick={() => void markRead(n)}
                      className={`w-full text-left px-3.5 py-2.5 border-b last:border-0 border-slate-100 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/70 ${
                        n.is_read ? 'opacity-70' : 'bg-sky-500/5'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold">{n.title}</span>
                        {!n.is_read && <span className="w-2 h-2 rounded-full bg-sky-500 shrink-0" />}
                      </div>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 line-clamp-2">
                        {n.message}
                      </p>
                    </button>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* User Profile */}
        <div className="relative">
          <button
            onClick={() => {
              setProfileOpen((o) => !o)
              setNotifOpen(false)
            }}
            className="flex items-center gap-2 px-2.5 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-sm"
          >
            <UserIcon className="w-4 h-4 text-sky-500" />
            <span className="hidden sm:inline font-medium max-w-36 truncate">{user?.full_name}</span>
            {user && <Badge label={user.role_name} />}
          </button>
          {profileOpen && user && (
            <div className="absolute right-0 mt-2 w-64 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl z-50 p-3 space-y-2.5">
              <div className="pb-2 border-b border-slate-200 dark:border-slate-800">
                <div className="text-sm font-semibold">{user.full_name}</div>
                <div className="text-xs text-slate-500">@{user.username} • {user.department}</div>
                <div className="text-xs text-slate-400 mt-0.5">{user.email}</div>
              </div>
              <button
                onClick={() => {
                  setProfileOpen(false)
                  setPwdModalOpen(true)
                }}
                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
              >
                <KeyRound className="w-3.5 h-3.5" />
                Change Password
              </button>
              <button
                onClick={() => {
                  setProfileOpen(false)
                  void logout()
                }}
                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded hover:bg-rose-50 dark:hover:bg-rose-950/40 text-rose-600 dark:text-rose-400 text-xs font-medium"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>

      <Modal open={pwdModalOpen} title="Change Password" onClose={() => setPwdModalOpen(false)}>
        <form onSubmit={handlePasswordChange} className="space-y-4">
          {pwdMsg && <div className="p-2.5 rounded bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 text-xs">{pwdMsg}</div>}
          {pwdErr && <div className="p-2.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-300 text-xs">{pwdErr}</div>}
          <div>
            <label className="block text-xs font-medium mb-1">Current Password</label>
            <input
              type="password"
              required
              value={curPwd}
              onChange={(e) => setCurPwd(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">New Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setPwdModalOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Close
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white hover:bg-sky-500">
              Update Password
            </button>
          </div>
        </form>
      </Modal>
    </header>
  )
}
