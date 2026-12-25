import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { RateLimitBanner } from './banners'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

const button = () => screen.getByRole<HTMLButtonElement>('button', { name: 'Try again' })

it('counts down, but a screen reader hears only the start and the end', () => {
  render(<RateLimitBanner retryAfter={3} onRetry={vi.fn()} />)
  const start = 'Too many tries. Please wait 3 seconds and try again.'
  expect(screen.getByRole('status').textContent).toBe(start)
  act(() => vi.advanceTimersByTime(2000))
  expect(screen.queryByText('Too many tries. Please wait 1 second and try again.')).not.toBeNull()
  expect(screen.getByRole('status').textContent).toBe(start)
  expect(button().disabled).toBe(true)
  act(() => vi.advanceTimersByTime(1000))
  expect(screen.getByRole('status').textContent).toBe('You can try again now.')
  expect(button().disabled).toBe(false)
})

it('gives long waits in minutes', () => {
  render(<RateLimitBanner retryAfter={840} onRetry={vi.fn()} />)
  expect(screen.getByRole('status').textContent).toBe('Too many tries. Please wait 14 minutes and try again.')
})
