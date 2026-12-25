import { useCallback, useEffect, useState } from 'react'
import { useSelector, useStore } from 'react-redux'
import { Navigate, Outlet, useLocation } from 'react-router'

import { refreshSession } from '../api/session'
import { BusyBanner } from '../components/ui/banners'
import type { Role } from '../features/auth/authSlice'
import { withReturn } from '../lib/returnPath'
import { Forbidden } from './Forbidden'
import { PageLoading } from './PageLoading'
import type { RootState } from './store'

/** Lets only signed-in people through; everyone else goes to the page that explains why (S20, PRD J7, BR-A7). */
export function ProtectedRoute() {
  const status = useSelector((s: RootState) => s.auth.status)
  const { pathname, search } = useLocation()
  const here = pathname + search

  switch (status) {
    case 'signedIn':
      return <Outlet />
    case 'unknown':
      return <ResumeSession />
    case 'signedOut':
      return <Navigate to={withReturn('/login', here)} replace />
    case 'expired':
      return <Navigate to={withReturn('/session-ended', here)} replace />
    case 'disabled':
      return <Navigate to="/account-disabled" replace />
    case 'loggedOut': // their own choice, so the next person isn't sent to this page
      return <Navigate to="/login" replace />
  }
}

/** After a page load the access token is gone (memory only), so ask for a new one with the refresh cookie. */
function ResumeSession() {
  const store = useStore()
  const [busy, setBusy] = useState(false)

  const resume = useCallback(async () => {
    setBusy(false)
    const outcome = await refreshSession(store, null)
    if (outcome.kind === 'unavailable') setBusy(true)
  }, [store])

  useEffect(() => {
    void resume()
  }, [resume])

  if (!busy) return <PageLoading />
  return (
    <main className="mx-auto max-w-2xl p-4 desktop:p-8">
      <BusyBanner onRetry={resume} />
    </main>
  )
}

/** The wrong kind of account sees the 403 page. The API checks the role too; this only picks the screen. */
function RoleRoute({ role }: { role: Role }) {
  const allowed = useSelector((s: RootState) => s.auth.role === role)
  return allowed ? <Outlet /> : <Forbidden />
}

export const UserRoute = () => <RoleRoute role="user" />
export const AdminRoute = () => <RoleRoute role="admin" />

/** `/`: admins have no money screens, so they start at Users (PRD BR-A10). */
export function Home() {
  const isAdmin = useSelector((s: RootState) => s.auth.role === 'admin')
  return <Navigate to={isAdmin ? '/admin/users' : '/dashboard'} replace />
}
