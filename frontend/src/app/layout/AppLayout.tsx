import { Outlet } from 'react-router'

// Signed-in shell. The navigation (left rail on desktop, bottom bar on phones) arrives with the first screens.
export function AppLayout() {
  return (
    <div className="min-h-screen bg-cool-white">
      <header className="border-b border-tint-5 bg-white px-6 py-4">
        <span className="font-semibold text-navy">Money Coach</span>
      </header>
      <main className="p-6">
        <Outlet />
      </main>
    </div>
  )
}
