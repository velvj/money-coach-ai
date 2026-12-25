import { render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { Provider } from 'react-redux'
import { createMemoryRouter, RouterProvider } from 'react-router'

import { createRoutes } from '../app/router'
import { makeStore } from '../app/store'
import { ToastProvider } from '../components/ui/toast'
import { sessionClosed, signedIn } from '../features/auth/authSlice'
import { server } from './server'
import { fakeToken } from './tokens'

/** Opens the real app at `path`. Without `who` it is a fresh page load: the app first asks for a session. */
export function openApp(path: string, who?: 'user' | 'admin' | 'signedOut') {
  const store = makeStore()
  if (who) store.dispatch(who === 'signedOut' ? sessionClosed(who) : signedIn(fakeToken('user-1', who)))
  const router = createMemoryRouter(createRoutes(), { initialEntries: [path] })
  render(
    <Provider store={store}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </Provider>,
  )
  return { store, address: () => router.state.location.pathname + router.state.location.search }
}

export const heading = (name: string) => screen.findByRole('heading', { level: 1, name })

export const answerRefresh = (status: number, body: object) =>
  server.use(http.post('*/api/v1/auth/refresh', () => HttpResponse.json(body, { status })))
