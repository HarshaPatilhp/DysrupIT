import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getStoredToken, setStoredToken } from '../api/client'
import type { UserOut } from '../types'

interface AuthContextValue {
  user: UserOut | null
  loading: boolean
  canWrite: boolean
  isAdmin: boolean
  login: (username: string, password: string) => Promise<UserOut>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserOut | null>(null)
  const [loading, setLoading] = useState<boolean>(true)

  const refreshUser = useCallback(async () => {
    const token = getStoredToken()
    if (!token) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const me = await api.get<UserOut>('/api/auth/me')
      setUser(me)
    } catch {
      setStoredToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshUser()
  }, [refreshUser])

  const login = async (username: string, password: string): Promise<UserOut> => {
    const res = await api.post<{ access_token: string; user: UserOut }>('/api/auth/login', {
      username,
      password,
    })
    setStoredToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const logout = async () => {
    try {
      await api.post('/api/auth/logout')
    } catch {
      // ignore session already expired
    }
    setStoredToken(null)
    setUser(null)
  }

  const canWrite = Boolean(user && user.role_name !== 'VIEWER')
  const isAdmin = Boolean(user && user.role_name === 'ADMIN')

  return (
    <AuthContext.Provider value={{ user, loading, canWrite, isAdmin, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
