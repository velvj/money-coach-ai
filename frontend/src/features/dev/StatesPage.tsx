import { ErrorPage } from '../../app/ErrorBoundary'
import { BusyBanner, ChangedElsewhereBanner, RateLimitBanner } from '../../components/ui/banners'
import { buttonStyles } from '../../components/ui/buttonStyles'
import { ChartSkeleton, StatCardsSkeleton, TableSkeleton } from '../../components/ui/Skeleton'
import { useToast } from '../../components/ui/toast'

const ignore = () => undefined

/** Development only (`npm run dev` → /dev/states): the parts of the approved "Shared states" sheet that have no
 *  page of their own yet. Not part of the production build. */
export function StatesPage() {
  const showToast = useToast()
  const toasts = [
    { kind: 'success', text: 'Saved' },
    { kind: 'success', text: 'Entry deleted', action: { label: 'Undo', onClick: ignore } },
    { kind: 'info', text: 'Export requested. Check Export history.' },
    { kind: 'error', text: 'Could not save. Please try again.' },
  ] as const
  return (
    <main id="main-content" tabIndex={-1} className="mx-auto max-w-6xl space-y-10 p-4 focus:outline-none desktop:p-8">
      <h1 className="font-heading text-3xl font-bold">Shared states</h1>
      <StatCardsSkeleton />
      <TableSkeleton />
      <ChartSkeleton />
      <div className="flex flex-wrap gap-3">
        {toasts.map((toast) => (
          <button
            key={toast.text}
            type="button"
            onClick={() => showToast(toast)}
            className={buttonStyles('outline', 'compact')}
          >
            {toast.text}
          </button>
        ))}
      </div>
      <BusyBanner onRetry={ignore} />
      <RateLimitBanner retryAfter={30} onRetry={ignore} />
      <ChangedElsewhereBanner />
      <ErrorPage requestId="4bf92f3577b34da6a3ce929d0e0e4736" />
    </main>
  )
}
