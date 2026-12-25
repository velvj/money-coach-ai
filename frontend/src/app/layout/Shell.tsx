import { type ReactNode, useEffect, useRef } from 'react'
import { NavLink, Outlet, useMatches } from 'react-router'

import { Icon } from '../../components/ui/Icon'
import type { IconName } from '../../components/ui/icons'
import { PictureTile } from '../../components/ui/PictureTile'
import { AccountMenu } from './AccountMenu'

export interface NavItem {
  to: string
  label: string
  icon: IconName
}

/** Every page inside a shell sets this as its route `handle`: the top bar shows it. */
export interface PageInfo {
  title: string
  picture: string
}

interface ShellProps {
  nav: readonly NavItem[]
  area?: string // the small word under the brand ("Admin")
  accountLabel: string
  bell?: ReactNode // S10 fills this slot (brick 3.4)
}

/** Sidebar, top bar and page area of the approved pages. On phones the sidebar is a drawer. */
export function Shell({ nav, area, accountLabel, bell }: ShellProps) {
  const drawer = useRef<HTMLDialogElement>(null)
  const page = useMatches().findLast((match) => match.handle)?.handle as PageInfo | undefined
  const closeDrawer = () => drawer.current?.close()

  useEffect(() => {
    // An open <dialog> blocks the page behind it, so it must close when the window grows to the desktop layout
    const desktop = matchMedia('(min-width: 769px)')
    desktop.addEventListener('change', closeDrawer)
    return () => desktop.removeEventListener('change', closeDrawer)
  }, [])

  return (
    <div className="min-h-screen desktop:pl-60">
      <title>{page ? `${page.title} - Money Coach` : 'Money Coach'}</title>
      <a
        href="#main-content"
        className="sr-only z-50 rounded-control bg-white px-4 py-3 font-semibold text-navy focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 hidden w-60 overflow-y-auto bg-navy-dark p-4 text-white desktop:block">
        <Brand area={area} />
        <Navigation items={nav} />
      </aside>

      {/* A modal <dialog>: the browser keeps focus inside, closes it on Esc and returns focus to the button */}
      <dialog
        ref={drawer}
        aria-label="Menu"
        onClick={(event) => {
          if (event.target === drawer.current) closeDrawer() // a click on the backdrop
        }}
        className="m-0 h-dvh max-h-none w-60 bg-navy-dark text-white backdrop:bg-navy-dark/50"
      >
        <div className="min-h-full p-4">
          <div className="flex items-start justify-between">
            <Brand area={area} />
            <button
              type="button"
              aria-label="Close navigation menu"
              onClick={closeDrawer}
              className="focus-on-navy inline-flex size-11 items-center justify-center rounded-control hover:bg-navy"
            >
              <Icon name="close" />
            </button>
          </div>
          <Navigation items={nav} onNavigate={closeDrawer} />
        </div>
      </dialog>

      <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-tint-5 bg-white px-4 desktop:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            aria-label="Open navigation menu"
            aria-haspopup="dialog"
            onClick={() => drawer.current?.showModal()}
            className="inline-flex size-11 shrink-0 items-center justify-center rounded-control border border-tint-5 hover:bg-tint-4 desktop:hidden"
          >
            <Icon name="menu" />
          </button>
          {page ? (
            <>
              <PictureTile src={page.picture} size="bar" />
              <h1 className="truncate font-heading text-xl font-bold tracking-tight">{page.title}</h1>
            </>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-2 desktop:gap-3">
          {bell}
          <AccountMenu label={accountLabel} />
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="mx-auto max-w-7xl p-4 focus:outline-none desktop:p-8">
        <Outlet />
      </main>
    </div>
  )
}

function Brand({ area }: { area?: string }) {
  return (
    <div className="px-2 pt-2 pb-6">
      <span className="block font-heading text-xl font-bold tracking-tight">Money Coach</span>
      {area ? <span className="mt-0.5 block text-sm font-medium text-tint-2">{area}</span> : null}
    </div>
  )
}

function Navigation({ items, onNavigate }: { items: readonly NavItem[]; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main navigation">
      <ul className="space-y-1">
        {items.map(({ to, label, icon }) => (
          <li key={to}>
            {/* NavLink sets aria-current="page" on the open page */}
            <NavLink
              to={to}
              onClick={onNavigate}
              className={({ isActive }) =>
                `focus-on-navy relative flex min-h-11 items-center gap-3 rounded-control px-3 ${
                  isActive
                    ? 'bg-navy font-semibold before:absolute before:inset-y-2 before:left-0 before:w-1 before:rounded-r before:bg-coral'
                    : 'text-white/85 hover:bg-navy/60 hover:text-white'
                }`
              }
            >
              <Icon name={icon} size={20} />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
