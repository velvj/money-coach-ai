import { type NavItem, Shell } from './Shell'

// PRD F16, S15-S19. "Change password" joins the account menu with the admin pages (BR-A10).
const NAV: readonly NavItem[] = [
  { to: '/admin/users', label: 'Users', icon: 'group' },
  { to: '/admin/templates', label: 'Default templates', icon: 'description' },
  { to: '/admin/library', label: 'Knowledge library', icon: 'menu_book' },
  { to: '/admin/usage', label: 'Usage and evals', icon: 'analytics' },
  { to: '/admin/failed-jobs', label: 'Failed jobs', icon: 'error' },
]

export function AdminLayout() {
  return <Shell nav={NAV} area="Admin" accountLabel="Admin" />
}
