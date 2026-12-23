import { useSelector } from 'react-redux'
import { Outlet } from 'react-router'

import { Forbidden } from './Forbidden'
import type { RootState } from './store'

// Admin pages: a signed-in user without the admin role sees 403 (S20). The server enforces it too (require_admin).
export function AdminRoute() {
  const role = useSelector((s: RootState) => s.auth.role)
  return role === 'admin' ? <Outlet /> : <Forbidden />
}
