import {
  type BaseQueryFn,
  createApi,
  type FetchArgs,
  fetchBaseQuery,
  type FetchBaseQueryError,
} from '@reduxjs/toolkit/query/react'

import type { RootState } from '../app/store'
import { sessionClosed } from '../features/auth/authSlice'
import { isProblem } from './problem'
import { refreshSession } from './session'

// ARCHITECTURE section 9: RTK Query base API with the auth header and re-auth. The endpoints are generated from
// the API schema into api/generated/ (`npm run codegen`); their paths already start with /api/v1.
const send = fetchBaseQuery({
  baseUrl: location.origin,
  prepareHeaders: (headers, { getState }) => {
    const token = (getState() as RootState).auth.accessToken
    if (token) headers.set('Authorization', `Bearer ${token}`)
    return headers
  },
})

// Here a 401 means "wrong password" and a disabled account is shown on the form itself (S2, PRD BR-A7).
const SIGN_IN_PATHS = new Set(['/api/v1/auth/login', '/api/v1/auth/signup'])

const sendWithReauth: BaseQueryFn<string | FetchArgs, unknown, FetchBaseQueryError> = async (args, api, extra) => {
  const before = (api.getState() as RootState).auth
  let result = await send(args, api, extra)
  if (!before.accessToken || SIGN_IN_PATHS.has(typeof args === 'string' ? args : args.url)) return result

  if (result.error?.status === 401) {
    const outcome = await refreshSession(api, before.accessToken)
    if (outcome.kind === 'unavailable') return { error: outcome.error }
    // Another tab may have logged in as someone else: never repeat one person's request as another person.
    const sameUser = (api.getState() as RootState).auth.userId === before.userId
    if (outcome.kind === 'refreshed' && sameUser) result = await send(args, api, extra)
  }
  if (isProblem(result.error, 'account-disabled')) api.dispatch(sessionClosed('disabled'))
  return result
}

export const baseApi = createApi({
  reducerPath: 'api',
  baseQuery: sendWithReauth,
  tagTypes: ['Transactions', 'Dashboard', 'Budgets', 'Quotas'],
  endpoints: () => ({}),
})
