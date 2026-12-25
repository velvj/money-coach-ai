import { expect, it } from 'vitest'

import { pageAfterLogin, safeReturnPath, withReturn } from './returnPath'

it('accepts pages of this app', () => {
  expect(safeReturnPath('/budgets?month=2026-12')).toBe('/budgets?month=2026-12')
})

it.each([
  null,
  '',
  'budgets',
  'https://evil.example/budgets',
  '//evil.example',
  '/\\evil.example',
  '/\t/evil.example',
  'javascript:alert(1)',
  '/login?return=/login',
  '/session-ended',
])('refuses %j', (value) => {
  expect(safeReturnPath(value)).toBeNull()
})

it('builds the link to the login page', () => {
  expect(withReturn('/login', '/budgets?month=2026-12')).toBe('/login?return=%2Fbudgets%3Fmonth%3D2026-12')
  expect(withReturn('/login', '/')).toBe('/login')
  expect(withReturn('/login', '//evil.example')).toBe('/login')
})

it.each([
  [null, 'user', '/'],
  ['/budgets?month=2026-12', 'user', '/budgets?month=2026-12'],
  ['/admin/users', 'user', '/'],
  ['/administrators', 'user', '/administrators'],
  [null, 'admin', '/'],
  ['/admin/usage?day=1', 'admin', '/admin/usage?day=1'],
  ['/budgets', 'admin', '/'],
  ['//evil.example', 'user', '/'],
] as const)('after login, %j for a %s opens %s (J7, BR-A10)', (value, role, page) => {
  expect(pageAfterLogin(value, role)).toBe(page)
})
