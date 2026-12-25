import { configureStore, createListenerMiddleware } from '@reduxjs/toolkit'

import { baseApi } from '../api/baseApi'
import authReducer from '../features/auth/authSlice'

export function makeStore() {
  const listener = createListenerMiddleware()
  const store = configureStore({
    reducer: {
      auth: authReducer,
      [baseApi.reducerPath]: baseApi.reducer,
    },
    middleware: (getDefault) => getDefault().prepend(listener.middleware).concat(baseApi.middleware),
  })
  // One person's cached data must never be shown to the next one: log out, session end, or a different login.
  listener.startListening({
    predicate: (_action, now, before) => {
      const previous = (before as RootState).auth.userId
      return previous !== null && previous !== (now as RootState).auth.userId
    },
    effect: () => {
      store.dispatch(baseApi.util.resetApiState())
    },
  })
  return store
}

export const store = makeStore()

export type AppStore = ReturnType<typeof makeStore>
export type RootState = ReturnType<AppStore['getState']>
export type AppDispatch = AppStore['dispatch']
