import type { ReactNode } from 'react'

import { Icon } from './Icon'

/** What went wrong in a form: above the form, or under the field that caused it. Read out when it appears. */
export function ErrorNote({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <div
      id={id}
      role="alert"
      className="flex items-start gap-2.5 rounded-control border border-coral bg-coral-bg px-3.5 py-3 text-sm font-medium"
    >
      <Icon name="warning" size={20} />
      <div>{children}</div>
    </div>
  )
}
