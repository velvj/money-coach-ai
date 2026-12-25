import type { Role } from '../features/auth/authSlice'

const NOT_A_DESTINATION = new Set(['/login', '/signup', '/session-ended', '/account-disabled'])

/** Where to go after login (PRD J7). The value comes from the address bar, so only a path inside this app is
 *  accepted; `//evil.example` or `https://…` would turn the login page into an open redirect. */
export function safeReturnPath(value: string | null): string | null {
  if (!value?.startsWith('/')) return null
  let url: URL
  try {
    url = new URL(value, location.origin)
  } catch {
    return null
  }
  if (url.origin !== location.origin || NOT_A_DESTINATION.has(url.pathname)) return null
  return url.pathname + url.search
}

/** The first page after login. A return address of the other role's area (a shared computer) would only show the
 *  403 page, so it is dropped; `/` then opens the dashboard, or Users for an admin (PRD J7, BR-A10). */
export function pageAfterLogin(value: string | null, role: Role | null): string {
  const path = safeReturnPath(value)
  if (!path) return '/'
  const isAdminPage = /^\/admin(?=[/?]|$)/i.test(path)
  return isAdminPage === (role === 'admin') ? path : '/'
}

/** `/login?return=%2Fbudgets`, or just `/login` when there is nowhere to return to. */
export function withReturn(page: string, target: string | null): string {
  const path = safeReturnPath(target)
  return path && path !== '/' ? `${page}?return=${encodeURIComponent(path)}` : page
}
