import { createSlice, type PayloadAction } from '@reduxjs/toolkit'

// ARCHITECTURE section 9: the access token lives in memory only (never localStorage).
export type Role = 'user' | 'admin'

export type SessionStatus =
  | 'unknown' // the page was just loaded: a refresh cookie may exist, nobody has asked yet
  | 'signedIn'
  | 'signedOut' // no session was found
  | 'loggedOut' // the user chose Log out
  | 'expired' // the session ended while in use → "Your session has ended" (S20)
  | 'disabled' // 403 account-disabled → "This account is disabled" (S20, PRD BR-A7)

export interface AuthState {
  status: SessionStatus
  accessToken: string | null
  userId: string | null
  role: Role | null
}

interface Identity {
  accessToken: string
  userId: string
  role: Role
}

/** Reads who the token is for. Only the API verifies tokens; this just picks the right screens. */
function readToken(accessToken: string): Identity {
  const payload = accessToken.split('.')[1]
  if (!payload) throw new Error('Unexpected access token')
  const { sub, role } = JSON.parse(atob(payload.replaceAll('-', '+').replaceAll('_', '/'))) as Record<string, unknown>
  if (typeof sub !== 'string' || (role !== 'user' && role !== 'admin')) throw new Error('Unexpected access token')
  return { accessToken, userId: sub, role }
}

const initialState: AuthState = { status: 'unknown', accessToken: null, userId: null, role: null }

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    signedIn: {
      prepare: (accessToken: string) => ({ payload: readToken(accessToken) }),
      reducer: (_state, action: PayloadAction<Identity>): AuthState => ({ status: 'signedIn', ...action.payload }),
    },
    sessionClosed: (
      _state,
      action: PayloadAction<Exclude<SessionStatus, 'unknown' | 'signedIn'>>,
    ): AuthState => ({ ...initialState, status: action.payload }),
  },
})

export const { signedIn, sessionClosed } = authSlice.actions
export default authSlice.reducer
