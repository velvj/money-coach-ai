import { createBrowserRouter, Navigate } from 'react-router'

import { LoginPage } from '../features/auth/LoginPage'
import { AdminRoute } from './AdminRoute'
import { ErrorBoundary } from './ErrorBoundary'
import { AppLayout } from './layout/AppLayout'
import { NotFound } from './NotFound'
import { ProtectedRoute } from './ProtectedRoute'

// Screens are added here as each feature is built (S1–S20).
export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage />, errorElement: <ErrorBoundary /> },
  {
    element: <ProtectedRoute />,
    errorElement: <ErrorBoundary />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          { path: 'dashboard', element: <p>Dashboard (F6)</p> },
          { path: 'admin', element: <AdminRoute />, children: [{ path: 'users', element: <p>Admin users (F16)</p> }] },
        ],
      },
    ],
  },
  { path: '*', element: <NotFound /> },
])
