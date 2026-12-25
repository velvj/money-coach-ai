import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { Provider } from 'react-redux'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { expect, it, vi } from 'vitest'

import { ToastProvider } from '../components/ui/toast'
import { sessionClosed, signedIn } from '../features/auth/authSlice'
import { server } from '../test/server'
import { fakeToken, problem } from '../test/tokens'
import { ErrorBoundary } from './ErrorBoundary'
import { createRoutes } from './router'
import { makeStore } from './store'

function open(path: string, role?: 'user' | 'admin') {
  const store = makeStore()
  if (role) store.dispatch(signedIn(fakeToken('user-1', role)))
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

const heading = (name: string) => screen.findByRole('heading', { level: 1, name })
const answerRefresh = (status: number, body: object) =>
  server.use(http.post('*/api/v1/auth/refresh', () => HttpResponse.json(body, { status })))

it('a user opens the app at the dashboard', async () => {
  const page = open('/', 'user')
  await heading('Dashboard')
  expect(page.address()).toBe('/dashboard')
  expect(screen.getByRole('link', { name: 'Dashboard' }).getAttribute('aria-current')).toBe('page')
})

it('every page opens, one after the other', async () => {
  open('/dashboard', 'user')
  await heading('Dashboard')
  for (const name of ['Transactions', 'Import', 'Budgets', 'Coach', 'Template', 'Exports', 'Settings']) {
    await userEvent.click(screen.getByRole('link', { name }))
    await heading(name)
    expect(await screen.findByText('This page is not built yet.')).not.toBeNull()
  }
})

it('an admin opens the app at Users (BR-A10)', async () => {
  const page = open('/', 'admin')
  await heading('Users')
  expect(page.address()).toBe('/admin/users')
  expect(screen.queryByRole('link', { name: 'Budgets' })).toBeNull()
})

it('the wrong kind of account sees the 403 page with the way back', async () => {
  open('/admin/users', 'user')
  await heading("You don't have access to this page")
  expect(screen.getByRole('link', { name: 'Go to dashboard' })).not.toBeNull()
})

it('an admin has no money pages', async () => {
  open('/budgets', 'admin')
  await heading("You don't have access to this page")
  expect(screen.getByRole('link', { name: 'Go to Users' })).not.toBeNull()
})

it('an unknown address shows the 404 page', async () => {
  open('/nothing-here', 'user')
  await heading("We can't find that page")
})

it('after a page reload the session continues on the same page (J7)', async () => {
  answerRefresh(200, { access_token: fakeToken(), expires_in: 900 })
  const page = open('/budgets')
  await heading('Budgets')
  expect(page.address()).toBe('/budgets')
})

it('without a session the login page remembers where to go', async () => {
  answerRefresh(401, problem(401))
  const page = open('/budgets?month=2026-12')
  await waitFor(() => expect(page.address()).toBe('/login?return=%2Fbudgets%3Fmonth%3D2026-12'))
})

it('a busy API on page load offers Try again instead of logging out', async () => {
  answerRefresh(503, problem(503))
  open('/budgets')
  const retry = await screen.findByRole('button', { name: 'Try again' })
  answerRefresh(200, { access_token: fakeToken(), expires_in: 900 })
  await userEvent.click(retry)
  await heading('Budgets')
})

it('an ended session explains itself and keeps the page (S20)', async () => {
  const page = open('/budgets', 'user')
  await heading('Budgets')
  page.store.dispatch(sessionClosed('expired'))
  await heading('Your session has ended')
  expect(screen.getByRole('link', { name: 'Log in again' }).getAttribute('href')).toBe('/login?return=%2Fbudgets')
})

it('a disabled account gets its own page (BR-A7)', async () => {
  const page = open('/budgets', 'user')
  await heading('Budgets')
  page.store.dispatch(sessionClosed('disabled'))
  await heading('This account is disabled')
  expect(screen.queryByText('Ask the person who runs this app.')).not.toBeNull()
})

it('Log out ends on the login page, without a return address', async () => {
  server.use(http.post('*/api/v1/auth/logout', () => new HttpResponse(null, { status: 204 })))
  const page = open('/budgets', 'user')
  await userEvent.click(await screen.findByRole('button', { name: 'Account menu, Account' }))
  await userEvent.click(screen.getByRole('button', { name: 'Log out' }))
  await waitFor(() => expect(page.address()).toBe('/login'))
})

it('a failed log out says so and stays', async () => {
  server.use(http.post('*/api/v1/auth/logout', () => HttpResponse.json(problem(503), { status: 503 })))
  const page = open('/budgets', 'user')
  await userEvent.click(await screen.findByRole('button', { name: 'Account menu, Account' }))
  await userEvent.click(screen.getByRole('button', { name: 'Log out' }))
  expect(await screen.findByText('Could not log out. Please try again.')).not.toBeNull()
  expect(page.address()).toBe('/budgets')
})

it('the account menu closes with Esc and gives focus back', async () => {
  open('/dashboard', 'user')
  const button = await screen.findByRole('button', { name: 'Account menu, Account' })
  await userEvent.click(button)
  await userEvent.keyboard('{Escape}')
  expect(button.getAttribute('aria-expanded')).toBe('false')
  expect(document.activeElement).toBe(button)
})

it.each([
  ['an API error shows its request ID', { status: 500, data: problem(500) }, true],
  ['any other error shows no details', new Error('balance is 45000'), false],
])('%s', async (_name, thrown, hasId) => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  const Broken = () => {
    throw thrown
  }
  const router = createMemoryRouter([{ path: '/', Component: Broken, ErrorBoundary }])
  render(
    <Provider store={makeStore()}>
      <RouterProvider router={router} />
    </Provider>,
  )
  await heading('Something went wrong')
  expect(screen.queryByText('4bf92f3577b34da6a3ce929d0e0e4736') !== null).toBe(hasId)
  expect(screen.queryByText(/45000/)).toBeNull()
  vi.restoreAllMocks()
})
