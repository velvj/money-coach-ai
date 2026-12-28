import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'

import { server } from './server'

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  server.resetHandlers()
  if (typeof document !== 'undefined') cleanup()
})
afterAll(() => server.close())

if (typeof document !== 'undefined') {
  // jsdom has neither; the real Web Locks are used in src/api/session.test.ts, which runs in Node
  Object.defineProperty(navigator, 'locks', {
    value: { request: (_name: string, run: () => Promise<unknown>) => run() },
  })
  window.matchMedia ??= () => new EventTarget() as MediaQueryList
}
