import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import { AppShell } from './components/layout/AppShell'
import { LoadingState } from './components/common/DataState'
import { LoginPage } from './pages/LoginPage'
import { DashboardPage } from './pages/DashboardPage'
import { InvestigationsPage } from './pages/InvestigationsPage'
import { InvestigationDetailPage } from './pages/InvestigationDetailPage'
import { ForensicEvidencePage } from './pages/ForensicEvidencePage'
import { ForensicExaminationPage } from './pages/ForensicExaminationPage'
import { ChainOfCustodyPage } from './pages/ChainOfCustodyPage'
import { OsintResearchPage } from './pages/OsintResearchPage'
import { OsintFindingsPage } from './pages/OsintFindingsPage'
import { ReportsPage } from './pages/ReportsPage'
import { ResearchEvaluationPage } from './pages/ResearchEvaluationPage'
import { UsersPage } from './pages/UsersPage'
import { SettingsPage } from './pages/SettingsPage'
import { AuditLogsPage } from './pages/AuditLogsPage'

function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode
  roles?: string[]
}) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <LoadingState message="Verifying TOI session..." />
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace />
  if (roles && !roles.includes(user.role_name)) return <Navigate to="/" replace />
  return <>{children}</>
}

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AppShell />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />
              <Route path="investigations" element={<InvestigationsPage />} />
              <Route path="investigations/:id" element={<InvestigationDetailPage />} />
              <Route path="forensics/evidence" element={<ForensicEvidencePage />} />
              <Route path="forensics/examinations" element={<ForensicExaminationPage />} />
              <Route path="forensics/examinations/:evidenceId" element={<ForensicExaminationPage />} />
              <Route path="forensics/custody" element={<ChainOfCustodyPage />} />
              <Route path="osint/research" element={<OsintResearchPage />} />
              <Route path="osint/findings" element={<OsintFindingsPage />} />
              <Route path="reports" element={<ReportsPage />} />
              <Route path="evaluation" element={<ResearchEvaluationPage />} />
              <Route
                path="admin/audit-logs"
                element={
                  <ProtectedRoute roles={['ADMIN', 'INVESTIGATOR', 'ANALYST']}>
                    <AuditLogsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="admin/users"
                element={
                  <ProtectedRoute roles={['ADMIN']}>
                    <UsersPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="admin/settings"
                element={
                  <ProtectedRoute roles={['ADMIN']}>
                    <SettingsPage />
                  </ProtectedRoute>
                }
              />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  )
}

export default App
