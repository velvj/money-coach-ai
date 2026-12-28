import type { ReactNode } from 'react'

import { Icon } from '../../components/ui/Icon'

interface AuthLayoutProps {
  title: string // browser tab
  heading: string
  text: string
  panel: ReactNode // the navy half; hidden on phones
  phoneText?: string // under the name on phones
  children: ReactNode
}

/** S1 and S2: the form on a white card, next to a navy panel. On phones the panel becomes a small top bar. */
export function AuthLayout({ title, heading, text, panel, phoneText, children }: AuthLayoutProps) {
  return (
    <div className="flex min-h-screen flex-col desktop:flex-row">
      <title>{`${title} - Money Coach`}</title>
      <header className="bg-linear-155/srgb from-navy-dark to-navy px-5 py-4 text-white desktop:hidden">
        <Brand tile="bg-coral text-navy-dark" />
        {phoneText ? <p className="mt-2.5 font-semibold">{phoneText}</p> : null}
      </header>

      <main className="flex flex-1 items-start justify-center px-4 pt-5 pb-9 desktop:w-[52%] desktop:flex-none desktop:items-center desktop:p-8">
        <div className="w-full max-w-[460px] rounded-[20px] border border-navy/5 bg-white p-5 shadow-[0_12px_36px_-8px_rgba(15,31,75,0.12)] desktop:p-8">
          <div className="mb-6 hidden desktop:block">
            <Brand tile="bg-navy text-white" />
          </div>
          <h1 className="font-heading text-[28px] leading-tight font-bold tracking-tight">{heading}</h1>
          <p className="mt-2 mb-6 text-navy-muted">{text}</p>
          {children}
        </div>
      </main>

      <aside className="hidden w-[48%] items-center justify-center bg-linear-155/srgb from-navy-dark to-navy px-11 py-8 text-white desktop:flex">
        <div className="flex w-full max-w-[460px] flex-col items-center">{panel}</div>
      </aside>
    </div>
  )
}

function Brand({ tile }: { tile: string }) {
  return (
    <div className="flex items-center gap-3">
      <span className={`flex size-10 items-center justify-center rounded-control ${tile}`}>
        <Icon name="account_balance_wallet" size={22} />
      </span>
      <span className="font-heading text-xl font-bold tracking-tight">Money Coach</span>
    </div>
  )
}

export const PanelHeading = ({ children }: { children: ReactNode }) => (
  <h2 className="text-center font-heading text-[32px] leading-tight font-bold tracking-tight">{children}</h2>
)

export const PanelPicture = ({ src }: { src: string }) => (
  <img alt="" src={src} width={512} height={512} className="panel-picture -my-3 size-[360px] object-contain" />
)
