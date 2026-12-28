/** A token with the API's claims (backend core/tokens.py). The signature is fake: only the API checks it. */
export function fakeToken(userId = 'user-1', role: 'user' | 'admin' = 'user', serial = 0): string {
  const part = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url')
  return `${part({ alg: 'EdDSA' })}.${part({ sub: userId, role, typ: 'access', jti: serial })}.signature`
}

export const problem = (status: number, type = 'about:blank', extra: object = {}) => ({
  type,
  title: 'Problem',
  status,
  request_id: '4bf92f3577b34da6a3ce929d0e0e4736',
  ...extra,
})
