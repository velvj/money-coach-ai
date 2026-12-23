import { createSlice, type PayloadAction } from '@reduxjs/toolkit'

// ARCHITECTURE section 9: the access token lives in memory only (never localStorage).
// F2 fills this in from login and refresh.
export type Role = 'user' | 'admin'

export interface AuthState {
  accessToken: string | null
  role: Role | null
}

const initialState: AuthState = { accessToken: null, role: null }

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    signedIn(state, action: PayloadAction<{ accessToken: string; role: Role }>) {
      state.accessToken = action.payload.accessToken
      state.role = action.payload.role
    },
    signedOut() {
      return initialState
    },
  },
})

export const { signedIn, signedOut } = authSlice.actions
export default authSlice.reducer
