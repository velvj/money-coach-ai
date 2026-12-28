import type { FetchBaseQueryError } from '@reduxjs/toolkit/query'

import type { RootState } from '../app/store'
import { sessionClosed, signedIn } from '../features/auth/authSlice'
import { isProblem } from './problem'

// The only code that uses the refresh cookie (ARCHITECTURE 9 and 11 "Refresh"; PRD BR-A3, J7).
//
// The API treats a refresh token that is used twice as stolen and ends the whole session. All tabs share one
// cookie, so two refreshes must never overlap:
//   1. inside a tab, every failed request waits for the same refresh (`inFlight`);
//   2. across tabs, a Web Lock lets one tab refresh at a time, and a BroadcastChannel gives the new access
//      token to the others, so they usually don't need to refresh at all.

interface Store {
  dispatch: (action: ReturnType<typeof signedIn> | ReturnType<typeof sessionClosed>) => unknown
  getState: () => unknown
}

export type RefreshOutcome =
  | { kind: 'refreshed' }
  | { kind: 'closed' } // ended or disabled: the auth state says which, and ProtectedRoute shows that page
  | { kind: 'unavailable'; error: FetchBaseQueryError } // busy or offline: the session may still be fine

const LOCK = 'refresh'
const CSRF_HEADER = { 'X-Requested-With': 'XMLHttpRequest' }
// The lock blocks every tab, so a hanging request must end.
const TIMEOUT_MS = 20_000

type Message = { type: 'signedIn'; accessToken: string } | { type: 'loggedOut' }
const channel = new BroadcastChannel('money-coach-session')

const auth = (store: Store) => (store.getState() as RootState).auth

/** Call once at start: follow sign-ins, refreshes and log-outs of the other tabs. */
export function followOtherTabs(store: Store): void {
  channel.onmessage = ({ data }: MessageEvent<Message>) => {
    store.dispatch(data.type === 'signedIn' ? signedIn(data.accessToken) : sessionClosed('loggedOut'))
  }
}

/** After sign-up, login or a refresh: keep the token in memory and share it with the other tabs. */
export function startSession(store: Store, accessToken: string): void {
  store.dispatch(signedIn(accessToken))
  channel.postMessage({ type: 'signedIn', accessToken } satisfies Message)
}

let inFlight: Promise<RefreshOutcome> | null = null

/** `rejectedToken`: the access token that got a 401, or null when the page was just loaded. */
export function refreshSession(store: Store, rejectedToken: string | null): Promise<RefreshOutcome> {
  inFlight ??= navigator.locks
    .request(LOCK, () => refreshUnderLock(store, rejectedToken))
    .finally(() => {
      inFlight = null
    })
  return inFlight
}

async function refreshUnderLock(store: Store, rejectedToken: string | null): Promise<RefreshOutcome> {
  const before = auth(store)
  // While this tab waited for the lock, another tab may have refreshed (new token) or logged out.
  if (before.accessToken && before.accessToken !== rejectedToken) return { kind: 'refreshed' }
  if (before.status !== 'signedIn' && before.status !== 'unknown') return { kind: 'closed' }

  let response: Response
  let body: unknown
  try {
    // Never tied to the caller's abort signal: leaving a page must not cut off a refresh half-way, because the
    // server may already have replaced the cookie.
    response = await post('/api/v1/auth/refresh')
    body = await response.json()
  } catch (error) {
    return { kind: 'unavailable', error: { status: 'FETCH_ERROR', error: String(error) } }
  }

  if (response.ok) {
    startSession(store, (body as { access_token: string }).access_token)
    return { kind: 'refreshed' }
  }
  const error: FetchBaseQueryError = { status: response.status, data: body }
  if (isProblem(error, 'account-disabled')) {
    store.dispatch(sessionClosed('disabled'))
    return { kind: 'closed' }
  }
  if (response.status === 401) {
    store.dispatch(sessionClosed(before.status === 'unknown' ? 'signedOut' : 'expired'))
    return { kind: 'closed' }
  }
  return { kind: 'unavailable', error } // 429, 503, 5xx: not a reason to log anyone out
}

/** Log out in every tab (PRD BR-A4). Takes the same lock, so it always sends the newest cookie.
 *  False = the server didn't confirm, so the session still exists and the user must be told. */
export async function logOut(store: Store): Promise<boolean> {
  return navigator.locks.request(LOCK, async () => {
    try {
      const response = await post('/api/v1/auth/logout')
      if (!response.ok) return false
    } catch {
      return false
    }
    store.dispatch(sessionClosed('loggedOut'))
    channel.postMessage({ type: 'loggedOut' } satisfies Message)
    return true
  })
}

function post(path: string): Promise<Response> {
  return fetch(new URL(path, location.origin), {
    method: 'POST',
    headers: CSRF_HEADER,
    signal: AbortSignal.timeout(TIMEOUT_MS),
  })
}
