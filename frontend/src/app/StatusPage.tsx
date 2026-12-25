import type { ReactNode } from 'react'
import { useSelector } from 'react-redux'

import { PictureTile } from '../components/ui/PictureTile'
import type { RootState } from './store'

/** The one layout of every full-page message (S20): picture, heading, words, what to do next. */
export function StatusPage(props: {
  picture: string
  code?: string
  title: string
  text: string
  children: ReactNode
}) {
  return (
    <div className="flex min-h-screen flex-col">
      <title>{`${props.title} - Money Coach`}</title>
      <header className="flex h-16 shrink-0 items-center border-b border-tint-5 bg-white px-4 desktop:px-8">
        <span className="mx-auto w-full max-w-7xl font-heading text-xl font-bold tracking-tight">Money Coach</span>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-10 desktop:py-16">
        <section className="flex w-full max-w-[560px] flex-col items-center rounded-card border border-tint-5 bg-white px-6 py-10 text-center shadow-[0_8px_24px_rgba(15,31,75,0.06)] desktop:p-12">
          <PictureTile src={props.picture} size="page" />
          {props.code ? <p className="mt-6 text-sm font-medium text-navy-muted">{props.code}</p> : null}
          <h1 className={`font-heading text-[28px] leading-tight font-bold ${props.code ? 'mt-2' : 'mt-7'}`}>
            {props.title}
          </h1>
          <p className="mt-3 max-w-[440px] leading-relaxed text-navy-muted">{props.text}</p>
          {props.children}
        </section>
      </main>
    </div>
  )
}

/** The way out: `/` sends a user to the dashboard and an admin to Users. */
export function useHomeLabel(): string {
  const isAdmin = useSelector((s: RootState) => s.auth.role === 'admin')
  return isAdmin ? 'Go to Users' : 'Go to dashboard'
}
