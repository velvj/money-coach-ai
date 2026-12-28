import { createContext, type ReactNode, use, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import { Icon } from './Icon'
import type { IconName } from './icons'

// S20 toasts: one at a time, closed after 5 seconds. The timer pauses while the toast is hovered or has keyboard
// focus (WCAG 2.2.1, PRD BR-C10).

export type CloseReason = 'action' | 'dismissed' | 'timeout' | 'replaced'

export interface ToastOptions {
  kind: 'success' | 'info' | 'error'
  text: string
  /** For example Undo. Focus moves to this button when the toast opens. */
  action?: { label: string; onClick: () => void }
  /** Runs exactly once. For Undo: every reason except 'action' means "go ahead and send the request". */
  onClose?: (reason: CloseReason) => void
}

type Toast = ToastOptions & { id: number }

const LIFETIME_MS = 5000
const ICONS: Record<ToastOptions['kind'], IconName> = { success: 'check_circle', info: 'info', error: 'warning' }

const ToastContext = createContext<((toast: ToastOptions) => void) | null>(null)

/** `const showToast = useToast(); showToast({ kind: 'success', text: 'Saved' })` */
export function useToast(): (toast: ToastOptions) => void {
  const show = use(ToastContext)
  if (!show) throw new Error('useToast needs <ToastProvider>')
  return show
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null)
  const current = useRef<Toast | null>(null) // read by close(), so a late timer can't close a newer toast

  const { show, close } = useMemo(() => {
    let lastId = 0
    function close(id: number, reason: CloseReason) {
      const open = current.current
      if (open?.id !== id) return
      current.current = null
      setToast(null)
      open.onClose?.(reason)
    }
    function show(options: ToastOptions) {
      if (current.current) close(current.current.id, 'replaced')
      const next = { ...options, id: ++lastId }
      current.current = next
      setToast(next)
    }
    return { show, close }
  }, [])

  const card = toast && <ToastCard key={toast.id} toast={toast} onClose={close} />
  const isError = toast?.kind === 'error'
  return (
    <ToastContext value={show}>
      {children}
      {/* Both regions stay in the page: a screen reader only announces changes inside a region it already knows */}
      <div className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex justify-center">
        <div role="status" className="contents">
          {isError ? null : card}
        </div>
        <div role="alert" className="contents">
          {isError ? card : null}
        </div>
      </div>
    </ToastContext>
  )
}

function ToastCard({ toast, onClose }: { toast: Toast; onClose: (id: number, reason: CloseReason) => void }) {
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const paused = hovered || focused
  const remaining = useRef(LIFETIME_MS)
  const card = useRef<HTMLDivElement>(null)
  const actionButton = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (paused) return
    const started = Date.now()
    const timer = setTimeout(() => onClose(toast.id, 'timeout'), remaining.current)
    return () => {
      clearTimeout(timer)
      remaining.current -= Date.now() - started
    }
  }, [paused, toast.id, onClose])

  // A layout effect, because its clean-up still sees the focused button; after a normal effect it is already gone
  useLayoutEffect(() => {
    const cameFrom = document.activeElement
    const element = card.current
    actionButton.current?.focus()
    return () => {
      // Closing removes the focused button; without this the keyboard user would land at the top of the page.
      if (!element?.contains(document.activeElement)) return
      const back = cameFrom instanceof HTMLElement && cameFrom.isConnected && cameFrom !== document.body
      ;(back ? cameFrom : document.getElementById('main-content'))?.focus()
    }
  }, [])

  const isError = toast.kind === 'error'
  return (
    <div
      ref={card}
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      className={`pointer-events-auto flex w-full max-w-lg items-center justify-between gap-3 rounded-control border py-2 pr-2 pl-4 shadow-lg ${
        isError ? 'border-coral bg-coral-bg' : 'border-tint-5 bg-white'
      }`}
    >
      <div className="flex min-w-0 items-center gap-3">
        <Icon name={ICONS[toast.kind]} className={isError ? '' : 'text-navy'} />
        <p className="font-medium">{toast.text}</p>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {toast.action ? (
          <button
            ref={actionButton}
            type="button"
            onClick={() => {
              toast.action?.onClick()
              onClose(toast.id, 'action')
            }}
            className="min-h-11 rounded-control px-2 text-sm font-semibold text-navy underline hover:bg-tint-1"
          >
            {toast.action.label}
          </button>
        ) : null}
        <button
          type="button"
          aria-label="Dismiss message"
          onClick={() => onClose(toast.id, 'dismissed')}
          className="inline-flex size-11 items-center justify-center rounded-control text-navy-muted hover:bg-tint-1 hover:text-navy-dark"
        >
          <Icon name="close" size={20} />
        </button>
      </div>
    </div>
  )
}
