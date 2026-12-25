import { setupServer } from 'msw/node'

/** The fake API (msw). An unexpected request fails the test. */
export const server = setupServer()
