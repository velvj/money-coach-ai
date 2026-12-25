// S20 loading skeletons. The container is `aria-busy` and says "Loading"; the grey blocks are decoration.
import type { ReactNode } from 'react'

function Block({ className }: { className: string }) {
  return (
    <div
      className={`animate-shimmer rounded-control bg-tint-4 bg-linear-to-r from-tint-4 via-tint-1 to-tint-4 bg-[length:200%_100%] ${className}`}
    />
  )
}

function Loading({ children }: { children: ReactNode }) {
  return (
    <div aria-busy="true">
      <span role="status" className="sr-only">
        Loading
      </span>
      {children}
    </div>
  )
}

const CARDS = [
  ['w-24', 'w-36', 'w-20'],
  ['w-28', 'w-32', 'w-24'],
  ['w-20', 'w-40', 'w-16'],
]

export function StatCardsSkeleton() {
  return (
    <Loading>
      <div className="grid gap-4 desktop:grid-cols-3">
        {CARDS.map(([label, value, note]) => (
          <div key={label} className="space-y-3 rounded-control border border-tint-1 p-4">
            <Block className={`h-4 ${label}`} />
            <Block className={`h-8 ${value}`} />
            <Block className={`h-3 ${note}`} />
          </div>
        ))}
      </div>
    </Loading>
  )
}

function Row({ height }: { height: string }) {
  return (
    <>
      <Block className={`col-span-5 ${height}`} />
      <Block className={`col-span-4 ${height}`} />
      <Block className={`col-span-3 ${height}`} />
    </>
  )
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <Loading>
      <div className="space-y-3">
        <div className="grid grid-cols-12 gap-3 border-b border-tint-1 pb-2">
          <Row height="h-4" />
        </div>
        {Array.from({ length: rows }, (_, i) => (
          <div key={i} className="grid grid-cols-12 gap-3 py-1">
            <Row height="h-5" />
          </div>
        ))}
      </div>
    </Loading>
  )
}

export function ChartSkeleton() {
  return (
    <Loading>
      <div className="space-y-3">
        <Block className="h-4 w-36" />
        <Block className="h-44 w-full" />
      </div>
    </Loading>
  )
}
