import { useEffect, useRef, useState } from 'react'
import { useStore } from 'react-redux'

import { logOut } from '../../api/session'
import { Icon } from '../../components/ui/Icon'
import { useToast } from '../../components/ui/toast'

export function AccountMenu({ label }: { label: string }) {
  const [open, setOpen] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const store = useStore()
  const showToast = useToast()

  useEffect(() => {
    if (!open) return
    function onPointerDown(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      setOpen(false)
      button.current?.focus()
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  async function handleLogOut() {
    setLeaving(true)
    // On success the auth state changes and ProtectedRoute opens the login page
    if (await logOut(store)) return
    setLeaving(false)
    showToast({ kind: 'error', text: 'Could not log out. Please try again.' })
  }

  return (
    <div ref={root} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls="account-menu"
        aria-label={`Account menu, ${label}`}
        onClick={() => setOpen((current) => !current)}
        className="flex min-h-11 items-center gap-2 rounded-control border border-tint-5 bg-white px-3 font-medium hover:bg-tint-4"
      >
        <span className="flex size-7 items-center justify-center rounded-full bg-navy text-white">
          <Icon name="person" size={18} />
        </span>
        <span className="hidden desktop:inline">{label}</span>
        <Icon name="keyboard_arrow_down" size={18} />
      </button>
      <div
        id="account-menu"
        hidden={!open}
        className="absolute right-0 z-40 mt-2 w-44 rounded-control border border-tint-5 bg-white p-1 shadow-[0_4px_12px_rgba(15,31,75,0.08)]"
      >
        <button
          type="button"
          disabled={leaving}
          onClick={handleLogOut}
          className="flex min-h-11 w-full items-center gap-2.5 rounded-control px-3 font-medium hover:bg-tint-4 disabled:text-navy-muted"
        >
          <Icon name="logout" size={20} />
          {leaving ? 'Logging out…' : 'Log out'}
        </button>
      </div>
    </div>
  )
}
