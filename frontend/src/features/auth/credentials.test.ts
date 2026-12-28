import { expect, it } from 'vitest'

import { emailProblem, newPasswordProblem, passwordStrength } from './credentials'

it.each(['a@b.co', 'name@example.com', 'first.last+tag@mail.example.in'])('accepts %j', (email) => {
  expect(emailProblem(email)).toBeNull()
})

it.each(['name', 'name@example', '@example.com', 'a b@example.com', 'a@b@example.com', 'a@example..com', `${'a'.repeat(250)}@b.co`])(
  'refuses %j',
  (email) => {
    expect(emailProblem(email)).toBe('Enter a valid email address, like name@example.com')
  },
)

it('asks for an email when there is none', () => {
  expect(emailProblem('')).toBe('Enter your email address.')
})

it.each([
  ['123456789', 'Use at least 10 characters'],
  ['1234567890', null],
  ['x'.repeat(128), null],
  ['x'.repeat(129), 'Use at most 128 characters'],
  ['😀'.repeat(5), 'Use at least 10 characters'], // 10 in JavaScript's `length`, 5 for the API
])('password %j → %j (BR-A1)', (password, problem) => {
  expect(newPasswordProblem(password)).toBe(problem)
})

it.each([
  ['', ''],
  ['Ab1!', 'Too short'],
  ['abcdefghij', 'Fair'],
  ['abcdefghijkl', 'Good'],
  ['Abcdefgh12', 'Good'],
  ['Abcdefghijkl12', 'Strong'],
])('strength of %j is %j', (password, word) => {
  expect(passwordStrength(password).word).toBe(word)
})
