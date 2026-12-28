import { StatCardsSkeleton, TableSkeleton } from '../components/ui/Skeleton'

/** While the session is resumed or the first page's code loads. */
export function PageLoading() {
  return (
    <main className="mx-auto max-w-7xl space-y-8 p-4 desktop:p-8">
      <StatCardsSkeleton />
      <TableSkeleton />
    </main>
  )
}
