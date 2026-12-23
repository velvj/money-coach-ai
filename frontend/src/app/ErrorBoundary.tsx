import { isRouteErrorResponse, useRouteError } from 'react-router'

import { NotFound } from './NotFound'

// Route-level error page (S20 "Error"). Never shows error text, which could contain user data.
export function ErrorBoundary() {
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFound />
  return (
    <main className="mx-auto max-w-xl p-8" role="alert">
      <h1 className="text-2xl font-semibold">Something went wrong</h1>
      <p className="mt-2 text-navy-muted">Please reload the page. If it keeps happening, contact support.</p>
    </main>
  )
}
