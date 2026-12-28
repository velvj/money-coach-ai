// @vitest-environment node
// Node, not jsdom: it has the real Web Locks and BroadcastChannel, so the locking itself is tested.
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { server } from '../test/server'
import { fakeToken, problem } from '../test/tokens'

const ORIGIN = 'http://app.test'
vi.stubGlobal('location', { origin: ORIGIN })

/** The API's side of ARCHITECTURE 11 "Refresh": one shared cookie; a second use of a token ends the session. */
class FakeApi {
  cookie: number | null = 1 // the browser's cookie jar, shared by all tabs
  valid = 1 // the only refresh token that still works
  access = fakeToken('user-1', 'user', 1) // the newest access token
  accepted = new Set([this.access]) // older ones also work until they expire
  refreshes = 0
  reused = false
  seen: string[] = []

  handlers = [
    http.post(`${ORIGIN}/api/v1/auth/refresh`, async ({ request }) => {
      this.refreshes++
      expect(request.headers.get('x-requested-with')).toBe('XMLHttpRequest')
      const sent = this.cookie
      if (sent === null || sent !== this.valid) {
        this.reused ||= sent !== null
        return HttpResponse.json(problem(401), { status: 401 })
      }
      this.valid++
      await new Promise((resolve) => setTimeout(resolve, 20)) // the new cookie arrives only with the answer
      this.cookie = this.valid
      this.access = fakeToken('user-1', 'user', this.valid)
      this.accepted.add(this.access)
      return HttpResponse.json({ access_token: this.access, expires_in: 900 })
    }),
    http.get(`${ORIGIN}/api/v1/thing`, ({ request }) => {
      const token = request.headers.get('authorization')?.replace('Bearer ', '') ?? ''
      this.seen.push(token)
      return this.accepted.has(token)
        ? HttpResponse.json({ ok: true })
        : HttpResponse.json(problem(401), { status: 401 })
    }),
  ]
}

/** A fresh copy of the app's modules: its own store and memory, like a browser tab. */
async function openTab(accessToken?: string) {
  vi.resetModules()
  const { makeStore } = await import('../app/store')
  const { baseApi } = await import('./baseApi')
  const session = await import('./session')
  const auth = await import('../features/auth/authSlice')
  const store = makeStore()
  session.followOtherTabs(store)
  if (accessToken) store.dispatch(auth.signedIn(accessToken))
  const api = baseApi.injectEndpoints({
    endpoints: (build) => ({
      thing: build.query<{ ok: boolean }, number>({ query: () => '/api/v1/thing' }),
      save: build.mutation<unknown, void>({ query: () => ({ url: '/api/v1/thing', method: 'POST' }) }),
      login: build.mutation<unknown, void>({ query: () => ({ url: '/api/v1/auth/login', method: 'POST' }) }),
    }),
  })
  return {
    store,
    session,
    auth,
    status: () => store.getState().auth.status,
    get: (id = 0) => store.dispatch(api.endpoints.thing.initiate(id)),
    save: () => store.dispatch(api.endpoints.save.initiate()),
    login: () => store.dispatch(api.endpoints.login.initiate()),
  }
}

const EXPIRED = fakeToken('user-1', 'user', 0)
let api: FakeApi

beforeEach(() => {
  api = new FakeApi()
  server.use(...api.handlers)
})
afterEach(() => vi.unstubAllEnvs())

describe('an expired access token', () => {
  it('is replaced silently and the request is repeated', async () => {
    const tab = await openTab(EXPIRED)
    expect((await tab.get()).data).toEqual({ ok: true })
    expect(api.refreshes).toBe(1)
    expect(api.seen).toEqual([EXPIRED, api.access])
  })

  it('causes one refresh when five requests fail together', async () => {
    const tab = await openTab(EXPIRED)
    const results = await Promise.all([1, 2, 3, 4, 5].map((id) => tab.get(id)))
    expect(results.every((r) => r.isSuccess)).toBe(true)
    expect(api.refreshes).toBe(1)
  })

  it('never sends the same refresh token from two tabs', async () => {
    const tabs = [await openTab(EXPIRED), await openTab(EXPIRED), await openTab(EXPIRED)]
    const results = await Promise.all(tabs.map((tab) => tab.get()))
    expect(results.every((r) => r.isSuccess)).toBe(true)
    expect(api.reused).toBe(false)
    expect(tabs.map((tab) => tab.status())).toEqual(['signedIn', 'signedIn', 'signedIn'])
  })

  it('is replaced in the other tabs too, without a second refresh', async () => {
    const [first, second] = [await openTab(EXPIRED), await openTab(EXPIRED)]
    await first.get()
    await vi.waitFor(() => expect(second.store.getState().auth.accessToken).toBe(api.access))
    await second.get()
    expect(api.refreshes).toBe(1)
  })
})

describe('a refresh that fails', () => {
  it('ends the session on 401', async () => {
    api.cookie = null
    const tab = await openTab(EXPIRED)
    expect((await tab.get()).isError).toBe(true)
    expect(tab.status()).toBe('expired')
  })

  it('shows the disabled page on 403 account-disabled', async () => {
    server.use(
      http.post(`${ORIGIN}/api/v1/auth/refresh`, () =>
        HttpResponse.json(problem(403, '/problems/account-disabled'), { status: 403 }),
      ),
    )
    const tab = await openTab(EXPIRED)
    await tab.get()
    expect(tab.status()).toBe('disabled')
  })

  it.each([429, 503])('keeps the session on %i and reports that error', async (status) => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json(problem(status), { status })))
    const tab = await openTab(EXPIRED)
    expect((await tab.get()).error).toMatchObject({ status })
    expect(tab.status()).toBe('signedIn')
  })

  it('is not repeated by every waiting request', async () => {
    server.use(
      http.post(`${ORIGIN}/api/v1/auth/refresh`, () => {
        api.refreshes++
        return HttpResponse.json(problem(503), { status: 503 })
      }),
    )
    const tab = await openTab(EXPIRED)
    await Promise.all([1, 2, 3, 4, 5].map((id) => tab.get(id)))
    expect(api.refreshes).toBe(1)
  })

  it('keeps the session when the network is down', async () => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.error()))
    const tab = await openTab(EXPIRED)
    expect((await tab.get()).error).toMatchObject({ status: 'FETCH_ERROR' })
    expect(tab.status()).toBe('signedIn')
  })
})

describe('opening the app', () => {
  it('resumes the session with the cookie', async () => {
    const tab = await openTab()
    expect(await tab.session.refreshSession(tab.store, null)).toEqual({ kind: 'refreshed' })
    expect(tab.store.getState().auth).toMatchObject({ status: 'signedIn', userId: 'user-1', role: 'user' })
  })

  it('without a session means signed out, not "your session has ended"', async () => {
    api.cookie = null
    const tab = await openTab()
    await tab.session.refreshSession(tab.store, null)
    expect(tab.status()).toBe('signedOut')
  })
})

it('a disabled account is noticed on any request (BR-A7)', async () => {
  server.use(
    http.get(`${ORIGIN}/api/v1/thing`, () =>
      HttpResponse.json(problem(403, '/problems/account-disabled'), { status: 403 }),
    ),
  )
  const tab = await openTab(fakeToken())
  await tab.get()
  expect(tab.status()).toBe('disabled')
  expect(api.refreshes).toBe(0)
})

it('a wrong password on the login form never triggers a refresh', async () => {
  server.use(http.post(`${ORIGIN}/api/v1/auth/login`, () => HttpResponse.json(problem(401), { status: 401 })))
  const tab = await openTab(EXPIRED)
  expect((await tab.login()).error).toMatchObject({ status: 401 })
  expect(api.refreshes).toBe(0)
})

it("never repeats one person's request as another person", async () => {
  const tab = await openTab(EXPIRED)
  const other = fakeToken('user-2')
  server.use(
    http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json({ access_token: other, expires_in: 900 })),
  )
  const senders: (string | null)[] = []
  server.use(
    http.post(`${ORIGIN}/api/v1/thing`, ({ request }) => {
      senders.push(request.headers.get('authorization'))
      return HttpResponse.json(problem(401), { status: 401 })
    }),
  )
  expect((await tab.save()).error).toBeDefined()
  expect(tab.store.getState().auth.userId).toBe('user-2')
  expect(senders).toEqual([`Bearer ${EXPIRED}`])
})

describe('log out', () => {
  it('logs out every tab and forgets the cached data', async () => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/logout`, () => new HttpResponse(null, { status: 204 })))
    const [first, second] = [await openTab(api.access), await openTab(api.access)]
    await first.get()
    expect(Object.keys(first.store.getState().api.queries)).toHaveLength(1)

    expect(await first.session.logOut(first.store)).toBe(true)
    expect(first.status()).toBe('loggedOut')
    await vi.waitFor(() => expect(first.store.getState().api.queries).toEqual({}))
    await vi.waitFor(() => expect(second.status()).toBe('loggedOut'))
  })

  it('stays signed in when the server did not confirm', async () => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/logout`, () => HttpResponse.json(problem(503), { status: 503 })))
    const tab = await openTab(api.access)
    expect(await tab.session.logOut(tab.store)).toBe(false)
    expect(tab.status()).toBe('signedIn')
  })
})
