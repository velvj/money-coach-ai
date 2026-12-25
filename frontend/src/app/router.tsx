import { createBrowserRouter, type RouteObject } from 'react-router'

import bell from '../assets/3d/bell.webp'
import books from '../assets/3d/books.webp'
import bubble from '../assets/3d/bubble.webp'
import cloud from '../assets/3d/cloud.webp'
import donut from '../assets/3d/donut.webp'
import folder from '../assets/3d/folder.webp'
import gauge from '../assets/3d/gauge.webp'
import gear from '../assets/3d/gear.webp'
import jar from '../assets/3d/jar.webp'
import receipts from '../assets/3d/receipts.webp'
import sheets from '../assets/3d/sheets.webp'
import tiles from '../assets/3d/tiles.webp'
import tray from '../assets/3d/tray.webp'
import users from '../assets/3d/users.webp'
import { ErrorBoundary } from './ErrorBoundary'
import { AdminRoute, GuestRoute, Home, ProtectedRoute, UserRoute } from './guards'
import type { PageInfo } from './layout/Shell'
import { NotFound } from './NotFound'
import { PageLoading } from './PageLoading'
import { AccountDisabled, SessionEnded } from './SessionPages'

// Every page's code is its own file, loaded when the page is opened (ARCHITECTURE 9 "Page speed").
// React Router empties a `lazy` object once its page has loaded, so two routes must never share one: that is why
// these are functions.
const placeholder = (): RouteObject['lazy'] => ({
  Component: async () => (await import('../features/placeholder/PlaceholderPage')).PlaceholderPage,
})

function page(path: string, title: string, picture: string, lazy = placeholder()): RouteObject {
  return { path, handle: { title, picture } satisfies PageInfo, lazy }
}

export const createRoutes = (): RouteObject[] => [
  {
    ErrorBoundary,
    HydrateFallback: PageLoading,
    children: [
      {
        Component: GuestRoute,
        children: [
          { path: 'signup', lazy: { Component: async () => (await import('../features/auth/SignupPage')).SignupPage } },
          { path: 'login', lazy: { Component: async () => (await import('../features/auth/LoginPage')).LoginPage } },
        ],
      },
      { path: 'session-ended', Component: SessionEnded },
      { path: 'account-disabled', Component: AccountDisabled },
      {
        Component: ProtectedRoute,
        children: [
          { index: true, Component: Home },
          {
            Component: UserRoute,
            children: [
              {
                lazy: { Component: async () => (await import('./layout/AppLayout')).AppLayout },
                children: [
                  page('dashboard', 'Dashboard', donut),
                  page('transactions', 'Transactions', receipts),
                  page('import', 'Import', cloud),
                  page('budgets', 'Budgets', jar),
                  page('notifications', 'Notifications', bell),
                  page('coach', 'Coach', bubble),
                  page('template', 'Template', tiles),
                  page('exports', 'Exports', folder),
                  page('settings', 'Settings', gear),
                ],
              },
            ],
          },
          {
            path: 'admin',
            Component: AdminRoute,
            children: [
              {
                lazy: { Component: async () => (await import('./layout/AdminLayout')).AdminLayout },
                children: [
                  page('users', 'Users', users),
                  page('templates', 'Default templates', sheets),
                  page('library', 'Knowledge library', books),
                  page('usage', 'Usage and evals', gauge),
                  page('failed-jobs', 'Failed jobs', tray),
                ],
              },
            ],
          },
        ],
      },
      ...(import.meta.env.DEV
        ? [{ path: 'dev/states', lazy: { Component: async () => (await import('../features/dev/StatesPage')).StatesPage } }]
        : []),
      { path: '*', Component: NotFound },
    ],
  },
]

export const createAppRouter = () => createBrowserRouter(createRoutes())
