// The API's rules for an email and a new password (backend auth/schemas.py, PRD BR-A1), checked here first so
// the user sees a problem next to the field. The API stays the judge.
const MIN_PASSWORD = 10
const MAX_PASSWORD = 128
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** For an `<input type="email">`: the browser itself removes spaces around the address. */
export function emailProblem(email: string): string | null {
  if (!email) return 'Enter your email address.'
  const valid = email.length <= 254 && EMAIL.test(email) && !email.includes('..')
  return valid ? null : 'Enter a valid email address, like name@example.com'
}

// Counted like Python does: an emoji is one character, although JavaScript's `length` says 2
const countCharacters = (text: string) => [...text].length

export function newPasswordProblem(password: string): string | null {
  const length = countCharacters(password)
  if (length < MIN_PASSWORD) return `Use at least ${MIN_PASSWORD} characters`
  return length > MAX_PASSWORD ? `Use at most ${MAX_PASSWORD} characters` : null
}

export interface Strength {
  level: 0 | 1 | 2 | 3 | 4
  word: string
}

/** Only a hint (approved S1 page); the rules are the length and the API's list of common passwords. */
export function passwordStrength(password: string): Strength {
  const length = countCharacters(password)
  if (length === 0) return { level: 0, word: '' }
  if (length < MIN_PASSWORD) return { level: 1, word: 'Too short' }
  const kinds = [/[a-z]/, /[A-Z]/, /[0-9]/, /[^a-zA-Z0-9]/].filter((kind) => kind.test(password)).length
  if (kinds >= 3 && length >= 14) return { level: 4, word: 'Strong' }
  if (kinds >= 3 || length >= 12) return { level: 3, word: 'Good' }
  return { level: 2, word: 'Fair' }
}
