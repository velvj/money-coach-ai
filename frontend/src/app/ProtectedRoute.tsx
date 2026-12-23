import { useSelector } from 'react-redux'
import { Navigate, Outlet, useLocation } from 'react-router'

import type { RootState } from './store'

// Signed-out visitors go to the login page, keeping where they wanted to go (`return`, ARCHITECTURE 9).
export function ProtectedRoute() {
  const token = useSelector((s: RootState) => s.auth.accessToken)
  const location = useLocation()
  if (!token) {
    const target = location.pathname + location.search
    return <Navigate to={`/login?return=${encodeURIComponent(target)}`} replace />
  }
  return <Outlet />
}
