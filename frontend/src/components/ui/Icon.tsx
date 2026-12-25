import { type IconName, icons } from './icons'

/** Decorative: the words next to it, or the button's `aria-label`, carry the meaning. */
export function Icon({ name, size = 24, className = '' }: { name: IconName; size?: number; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 -960 960 960"
      width={size}
      height={size}
      fill="currentColor"
      className={`shrink-0 ${className}`}
    >
      <path d={icons[name]} />
    </svg>
  )
}
