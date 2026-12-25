// RFC 9457 problem details, the one error format of the API (ARCHITECTURE 8).
export interface Problem {
  type: string
  title: string
  status: number
  detail?: string
  request_id?: string
  retry_after?: number
}

/** The problem inside an RTK Query error (`{ status, data }`), or null for network errors and anything else. */
export function getProblem(error: unknown): Problem | null {
  const data = (error as { data?: unknown } | null | undefined)?.data
  return typeof data === 'object' && data !== null && typeof (data as Problem).type === 'string'
    ? (data as Problem)
    : null
}

/** `isProblem(error, 'account-disabled')`: tells two answers with the same status apart. */
export function isProblem(error: unknown, name: string): boolean {
  return getProblem(error)?.type === `/problems/${name}`
}
