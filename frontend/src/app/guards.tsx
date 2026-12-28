import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { useSelector, useStore } from 'react-redux'
import { Navigate, Outlet, useLocation, useSearchParams } from 'react-router'

import { refreshSession } from '../api/session'
import { BusyBanner } from '../components/ui/banners'
import type { Role } from '../features/auth/authSlice'
import { pageAfterLogin, withReturn } from '../lib/returnPath'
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
      return (
        <ResumeSession
          waiting={<PageLoading />}
          unavailable={(retry) => (
            <main className="mx-auto max-w-2xl p-4 desktop:p-8">
              <BusyBanner onRetry={retry} />
            </main>
          )}
        />
      )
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

/** Sign up and Log in, for people who are not signed in. The forms only start the session; this is the one place
 *  that then opens the app, also when another tab logs in. */
export function GuestRoute() {
  const { status, role } = useSelector((s: RootState) => s.auth)
  const [params] = useSearchParams()

  if (status === 'signedIn') return <Navigate to={pageAfterLogin(params.get('return'), role)} replace />
  // The form waits for the answer: a late "no session" would close the session a fast login just opened.
  if (status === 'unknown') return <ResumeSession waiting={null} unavailable={() => <Outlet />} />
  return <Outlet />
}

/** After a page load the access token is gone (memory only), so ask for a new one with the refresh cookie. */
function ResumeSession(props: { waiting: ReactNode; unavailable: (retry: () => void) => ReactNode }) {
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

  return busy ? props.unavailable(resume) : props.waiting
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
