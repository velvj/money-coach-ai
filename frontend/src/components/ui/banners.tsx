import { type ReactNode, useEffect, useState } from 'react'

import { buttonStyles } from './buttonStyles'
import { Icon } from './Icon'
import type { IconName } from './icons'

// S20 messages inside a page. Show one at a time.

function Banner({ icon, children, action }: { icon: IconName; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col justify-between gap-4 rounded-control border border-coral bg-coral-bg p-4 desktop:flex-row desktop:items-center">
      <div className="flex items-start gap-3 desktop:items-center">
        <Icon name={icon} />
        {children}
      </div>
      {action}
    </div>
  )
}

function TryAgain({ onRetry, disabled = false }: { onRetry: () => void; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onRetry}
      disabled={disabled}
      className={`self-start desktop:self-auto ${buttonStyles('outline', 'compact')}`}
    >
      Try again
    </button>
  )
}

/** 503, or the API can't be reached. */
export function BusyBanner({ onRetry }: { onRetry: () => void }) {
  return (
    <Banner icon="warning" action={<TryAgain onRetry={onRetry} />}>
      <p role="status">We are busy right now. Please try again in a moment.</p>
    </Banner>
  )
}

function waitText(seconds: number): string {
  if (seconds <= 0) return 'You can try again now.'
  const [count, unit] = seconds < 60 ? [seconds, 'second'] : [Math.ceil(seconds / 60), 'minute']
  return `Too many tries. Please wait ${count} ${unit}${count === 1 ? '' : 's'} and try again.`
}

/** 429. `retryAfter` = the problem's `retry_after` in seconds. Give it a new `key` for each new 429. */
export function RateLimitBanner({ retryAfter, onRetry }: { retryAfter: number; onRetry: () => void }) {
  // Counts to a fixed moment: browsers slow down timers in background tabs.
  const [until] = useState(() => Date.now() + retryAfter * 1000)
  const [left, setLeft] = useState(retryAfter)
  const done = left <= 0

  useEffect(() => {
    if (done) return
    const timer = setInterval(() => setLeft(Math.ceil((until - Date.now()) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [until, done])

  return (
    <Banner icon="schedule" action={<TryAgain onRetry={onRetry} disabled={!done} />}>
      <p aria-hidden="true">{waitText(left)}</p>
      {/* Read out at the start and at the end, not every second */}
      <p role="status" className="sr-only">
        {waitText(done ? 0 : retryAfter)}
      </p>
    </Banner>
  )
}

/** 412: someone, or another tab, changed the row first (ARCHITECTURE 8 "Edits"). */
export function ChangedElsewhereBanner() {
  return (
    <div role="status" className="flex items-start gap-3 rounded-control border border-tint-2 bg-tint-1 p-4 desktop:items-center">
      <Icon name="info" className="text-navy" />
      <p>This changed in another tab or device. We reloaded the latest version.</p>
    </div>
  )
}
