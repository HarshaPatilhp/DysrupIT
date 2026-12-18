import React, { useCallback, useEffect, useState } from 'react'
import { Plus, UserCog } from 'lucide-react'
import { api } from '../api/client'
import type { UserOut, UserRoleName } from '../types'
import { Badge } from '../components/common/Badge'
import { ErrorBanner, LoadingState } from '../components/common/DataState'
import { Modal } from '../components/common/Modal'

export function UsersPage() {
  const [users, setUsers] = useState<UserOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const [createOpen, setCreateOpen] = useState(false)
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [department, setDepartment] = useState('Digital Investigations')
  const [roleName, setRoleName] = useState<UserRoleName>('INVESTIGATOR')
  const [password, setPassword] = useState('')
  const [formErr, setFormErr] = useState<string | null>(null)

  const [editUser, setEditUser] = useState<UserOut | null>(null)
  const [editRole, setEditRole] = useState<UserRoleName>('INVESTIGATOR')
  const [editActive, setEditActive] = useState(true)
  const [editDept, setEditDept] = useState('')
  const [editPwd, setEditPwd] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.get<UserOut[]>('/api/users')
      setUsers(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setFormErr(null)
    try {
      await api.post('/api/users', {
        username,
        email,
        full_name: fullName,
        department,
        role_name: roleName,
        password,
      })
      setCreateOpen(false)
      setUsername('')
      setEmail('')
      setFullName('')
      setPassword('')
      setMsg(`User '${username}' created successfully.`)
      await load()
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : 'User creation failed.')
    }
  }

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editUser) return
    await api.patch(`/api/users/${editUser.id}`, {
      role_name: editRole,
      is_active: editActive,
      department: editDept,
      password: editPwd.trim() ? editPwd : undefined,
    })
    setEditUser(null)
    setEditPwd('')
    setMsg(`Updated account '@${editUser.username}'.`)
    await load()
  }

  if (loading) return <LoadingState message="Loading users and RBAC directory..." />
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">User &amp; Role Management</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Role-based access control administration (ADMIN, INVESTIGATOR, ANALYST, VIEWER).
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium"
        >
          <Plus className="w-4 h-4" />
          Create User
        </button>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-200">
          {msg}
        </div>
      )}

      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/60 text-[11px] uppercase text-slate-500">
            <tr>
              <th className="text-left px-4 py-3">User</th>
              <th className="text-left px-4 py-3">Department</th>
              <th className="text-left px-4 py-3">Role</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-left px-4 py-3">Last Login</th>
              <th className="text-right px-4 py-3">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-3">
                  <div className="font-semibold">
                    {u.full_name}{' '}
                    {u.is_synthetic && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-600 dark:text-amber-300">
                        Demo
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-500">
                    @{u.username} • {u.email}
                  </div>
                </td>
                <td className="px-4 py-3 text-xs">{u.department}</td>
                <td className="px-4 py-3">
                  <Badge label={u.role_name} />
                </td>
                <td className="px-4 py-3 text-xs">
                  <span className={u.is_active ? 'text-emerald-500 font-medium' : 'text-rose-500 font-medium'}>
                    {u.is_active ? 'Active' : 'Disabled'}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">
                  {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : 'Never'}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => {
                      setEditUser(u)
                      setEditRole(u.role_name)
                      setEditActive(u.is_active)
                      setEditDept(u.department)
                    }}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 text-xs hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <UserCog className="w-3.5 h-3.5" />
                    Edit
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal open={createOpen} title="Create Authorized User" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate} className="space-y-3.5">
          {formErr && (
            <div className="p-2.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-300 text-xs">{formErr}</div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Username</label>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Role</label>
              <select
                value={roleName}
                onChange={(e) => setRoleName(e.target.value as UserRoleName)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
              >
                <option value="ADMIN">ADMIN</option>
                <option value="INVESTIGATOR">INVESTIGATOR</option>
                <option value="ANALYST">ANALYST</option>
                <option value="VIEWER">VIEWER</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Full Name</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Department</label>
              <input
                type="text"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Initial Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Create User
            </button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(editUser)} title={`Edit User @${editUser?.username || ''}`} onClose={() => setEditUser(null)}>
        <form onSubmit={handleUpdate} className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1">Assigned Role</label>
            <select
              value={editRole}
              onChange={(e) => setEditRole(e.target.value as UserRoleName)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
            >
              <option value="ADMIN">ADMIN</option>
              <option value="INVESTIGATOR">INVESTIGATOR</option>
              <option value="ANALYST">ANALYST</option>
              <option value="VIEWER">VIEWER</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Department</label>
            <input
              type="text"
              value={editDept}
              onChange={(e) => setEditDept(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Reset Password (Optional)</label>
            <input
              type="password"
              minLength={8}
              value={editPwd}
              onChange={(e) => setEditPwd(e.target.value)}
              placeholder="Leave blank to keep unchanged"
              className="w-full px-3 py-2 rounded-md border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
            />
          </div>
          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={editActive}
              onChange={(e) => setEditActive(e.target.checked)}
            />
            Account Active
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setEditUser(null)} className="px-3 py-1.5 text-sm rounded border border-slate-300 dark:border-slate-700">
              Cancel
            </button>
            <button type="submit" className="px-4 py-1.5 text-sm rounded bg-sky-600 text-white">
              Save Changes
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
