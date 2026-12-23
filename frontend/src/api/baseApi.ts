import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react'

import type { RootState } from '../app/store'

// ARCHITECTURE section 9: RTK Query base API with the auth header.
// F2 adds re-auth (on 401 → one shared refresh call → retry, Web Locks + BroadcastChannel across tabs).
// Endpoints are generated from /openapi.json into api/generated/ as features arrive.
export const baseApi = createApi({
  reducerPath: 'api',
  baseQuery: fetchBaseQuery({
    baseUrl: '/api/v1',
    prepareHeaders: (headers, { getState }) => {
      const token = (getState() as RootState).auth.accessToken
      if (token) headers.set('Authorization', `Bearer ${token}`)
      return headers
    },
  }),
  tagTypes: ['Transactions', 'Dashboard', 'Budgets', 'Quotas'],
  endpoints: () => ({}),
})
