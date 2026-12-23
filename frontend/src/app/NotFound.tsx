import { Link } from 'react-router'

// S20 404 page. The full design (picture, help email) comes with the S20 screen work.
export function NotFound() {
  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-navy-muted">This page doesn't exist or has moved.</p>
      <Link to="/" className="mt-6 inline-block font-medium text-navy underline">
        Go to the start page
      </Link>
    </main>
  )
}
