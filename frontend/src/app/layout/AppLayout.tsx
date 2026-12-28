import { type NavItem, Shell } from './Shell'

const NAV: readonly NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: '/transactions', label: 'Transactions', icon: 'receipt_long' },
  { to: '/import', label: 'Import', icon: 'upload_file' },
  { to: '/budgets', label: 'Budgets', icon: 'pie_chart' },
  { to: '/coach', label: 'Coach', icon: 'psychology' },
  { to: '/template', label: 'Template', icon: 'description' },
  { to: '/exports', label: 'Exports', icon: 'download' },
  { to: '/settings', label: 'Settings', icon: 'settings' },
]

export function AppLayout() {
  return <Shell nav={NAV} accountLabel="Account" />
}
