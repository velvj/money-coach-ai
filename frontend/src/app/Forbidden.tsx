import { Link } from 'react-router'

// S20 403 page. The full design comes with the S20 screen work.
export function Forbidden() {
  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">You don't have access to this page</h1>
      <p className="mt-2 text-navy-muted">It's for a different kind of account.</p>
      <Link to="/" className="mt-6 inline-block font-medium text-navy underline">
        Go to the start page
      </Link>
    </main>
  )
}
