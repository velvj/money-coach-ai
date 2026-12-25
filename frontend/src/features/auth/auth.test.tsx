import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { expect, it } from 'vitest'

import { answerRefresh, heading, openApp } from '../../test/openApp'
import { server } from '../../test/server'
import { fakeToken, problem } from '../../test/tokens'

const session = (role: 'user' | 'admin' = 'user') => ({ access_token: fakeToken('user-1', role), expires_in: 900 })

/** Answers sign-up or login, and returns the bodies that were sent. */
function answer(path: 'signup' | 'login', status: number, body: object) {
  const sent: unknown[] = []
  server.use(
    http.post(`*/api/v1/auth/${path}`, async ({ request }) => {
      sent.push(await request.json())
      return HttpResponse.json(body, { status })
    }),
  )
  return sent
}

const email = () => screen.findByLabelText<HTMLInputElement>('Email')
const password = () => screen.getByLabelText<HTMLInputElement>('Password')

/** The messages on the page. The toast area is an alert too, always there and usually empty. */
const alerts = () => screen.getAllByRole('alert').filter((alert) => alert.textContent)
const messages = () => alerts().map((alert) => alert.textContent)
const findMessages = async () => {
  await waitFor(() => expect(alerts()).not.toHaveLength(0))
  return messages()
}

async function submit(button: 'Create account' | 'Log in', address = 'asha@example.com', secret = 'monsoon-kettle-7') {
  await userEvent.type(await email(), address)
  await userEvent.type(password(), secret)
  await userEvent.click(screen.getByRole('button', { name: button }))
}

it('sign up logs in and opens the app, with nothing in browser storage (J1, BR-A2)', async () => {
  const sent = answer('signup', 201, session())
  const page = openApp('/signup', 'signedOut')
  await submit('Create account', ' asha@example.com ')
  await heading('Dashboard')
  expect(page.address()).toBe('/dashboard')
  expect(sent).toEqual([{ email: 'asha@example.com', password: 'monsoon-kettle-7' }])
  expect(localStorage.length + sessionStorage.length).toBe(0)
})

it('an empty form is not sent; both problems show and the first field gets the focus', async () => {
  openApp('/signup', 'signedOut')
  await email()
  await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
  expect(messages()).toEqual([
    'Enter your email address.',
    'Use at least 10 characters',
  ])
  expect(document.activeElement).toBe(await email())
})

it('a problem shows after leaving the field and goes away once fixed', async () => {
  openApp('/signup', 'signedOut')
  await userEvent.type(await email(), 'asha')
  expect(messages()).toEqual([])
  await userEvent.tab()
  expect(messages()).toEqual(['Enter a valid email address, like name@example.com'])
  expect((await email()).getAttribute('aria-describedby')).toBe(alerts()[0]?.id)
  await userEvent.type(await email(), '@example.com')
  expect(messages()).toEqual([])
})

it('leaving an empty field, or pressing a link, shows no problem', async () => {
  const page = openApp('/signup', 'signedOut')
  await userEvent.click(await email())
  await userEvent.tab()
  expect(messages()).toEqual([])
  await userEvent.type(await email(), 'asha')
  const link = screen.getByRole('link', { name: 'Log in' })
  await userEvent.pointer({ keys: '[MouseLeft>]', target: link }) // button down: the field has lost the focus
  expect(messages()).toEqual([])
  await userEvent.click(link)
  await heading('Welcome back')
  expect(page.address()).toBe('/login')
})

it('a too common password shows at the field until it is changed, and is not sent twice (BR-A1)', async () => {
  const sent = answer('signup', 422, problem(422, '/problems/password-too-common'))
  openApp('/signup', 'signedOut')
  await submit('Create account', 'asha@example.com', 'password123')
  expect(await findMessages()).toEqual(['This password is too common. Choose another one.'])
  await waitFor(() => expect(document.activeElement).toBe(password()))
  expect(password().getAttribute('aria-invalid')).toBe('true')

  await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
  expect(sent).toHaveLength(1)
  await userEvent.type(password(), '-kettle')
  expect(messages()).toEqual([])
})

it.each([
  [409, problem(409, '/problems/email-taken'), 'This email already has an account. Log in instead.'],
  [429, problem(429, 'about:blank', { retry_after: 2400 }), 'Too many new accounts from this network. Try again in 40 minutes.'],
  [503, problem(503), 'We are busy right now. Please try again in a moment.'],
])('sign up, answer %i', async (status, body, message) => {
  answer('signup', status, body)
  const page = openApp('/signup', 'signedOut')
  await submit('Create account')
  expect(await findMessages()).toEqual([message])
  expect(page.address()).toBe('/signup')
  expect(password().value).toBe('monsoon-kettle-7')
})

it('login goes back to the page the user came from (J7)', async () => {
  const sent = answer('login', 200, session())
  const page = openApp('/login?return=%2Fbudgets%3Fmonth%3D2026-12', 'signedOut')
  await submit('Log in')
  await heading('Budgets')
  expect(page.address()).toBe('/budgets?month=2026-12')
  expect(sent).toEqual([{ email: 'asha@example.com', password: 'monsoon-kettle-7' }])
})

it.each(['/login', '/login?return=%2Fbudgets'])('an admin goes from %s to Users (BR-A10)', async (path) => {
  answer('login', 200, session('admin'))
  const page = openApp(path, 'signedOut')
  await submit('Log in')
  await heading('Users')
  expect(page.address()).toBe('/admin/users')
})

it.each([
  [401, problem(401), 'Email or password is incorrect.'],
  [429, problem(429, 'about:blank', { retry_after: 700 }), 'Too many attempts. Try again in 12 minutes.'],
  [
    403,
    problem(403, '/problems/account-disabled'),
    'This account has been disabled.Ask the person who runs this app.',
  ],
  [503, problem(503), 'We are busy right now. Please try again in a moment.'],
])('login, answer %i', async (status, body, message) => {
  answer('login', status, body)
  const page = openApp('/login', 'signedOut')
  await submit('Log in')
  expect(await findMessages()).toEqual([message])
  expect(page.address()).toBe('/login')
})

it('login without a connection says busy', async () => {
  server.use(http.post('*/api/v1/auth/login', () => HttpResponse.error()))
  openApp('/login', 'signedOut')
  await submit('Log in')
  expect(await findMessages()).toEqual(['We are busy right now. Please try again in a moment.'])
})

it('pressing twice sends once, and the button says what happens', async () => {
  let release = () => {}
  const waiting = new Promise<void>((resolve) => (release = resolve))
  let sent = 0
  server.use(
    http.post('*/api/v1/auth/login', async () => {
      sent += 1
      await waiting
      return HttpResponse.json(session())
    }),
  )
  openApp('/login', 'signedOut')
  await submit('Log in')
  await userEvent.click(await screen.findByRole('button', { name: 'Logging in…' }))
  release()
  await heading('Dashboard')
  expect(sent).toBe(1)
})

it('the eye button shows and hides the password', async () => {
  openApp('/login', 'signedOut')
  await email()
  expect(password().type).toBe('password')
  await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
  expect(password().type).toBe('text')
  await userEvent.click(screen.getByRole('button', { name: 'Hide password' }))
  expect(password().type).toBe('password')
})

it.each(['/login', '/signup'])('%s with a live session opens the app', async (path) => {
  answerRefresh(200, session())
  const page = openApp(path)
  await heading('Dashboard')
  expect(page.address()).toBe('/dashboard')
})

it.each([401, 503])('login shows its form when the session check answers %i', async (status) => {
  answerRefresh(status, problem(status))
  openApp('/login')
  await heading('Welcome back')
})
