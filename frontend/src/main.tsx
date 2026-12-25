import './index.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'
import { RouterProvider } from 'react-router/dom'

import { followOtherTabs } from './api/session'
import { createAppRouter } from './app/router'
import { store } from './app/store'
import { ToastProvider } from './components/ui/toast'

const root = document.getElementById('root')
if (!root) throw new Error('Missing #root element')

followOtherTabs(store)
const router = createAppRouter()

createRoot(root).render(
  <StrictMode>
    <Provider store={store}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </Provider>
  </StrictMode>,
)
