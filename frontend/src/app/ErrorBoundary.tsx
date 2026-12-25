import { useState } from 'react'
import { isRouteErrorResponse, useRouteError } from 'react-router'

import { getProblem } from '../api/problem'
import stormcloud from '../assets/3d/stormcloud.webp'
import { SupportLine } from '../components/SupportLine'
import { buttonStyles } from '../components/ui/buttonStyles'
import { Icon } from '../components/ui/Icon'
import { NotFound } from './NotFound'
import { StatusPage, useHomeLabel } from './StatusPage'

/** Catches every error below a route. Never shows the error text, which could contain user data.
 *  A screen that can't work without its data may throw the RTK Query error; its request ID is then shown. */
export function ErrorBoundary() {
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFound />
  return <ErrorPage requestId={getProblem(error)?.request_id} />
}

// S20 "Something went wrong" (Stitch e00cd273)
export function ErrorPage({ requestId }: { requestId?: string }) {
  return (
    <StatusPage
      picture={stormcloud}
      title="Something went wrong"
      text={
        requestId
          ? 'Please try again. If it keeps happening, share this request ID with support.'
          : 'Please try again. If it keeps happening, ask for help.'
      }
    >
      {requestId ? <RequestId value={requestId} /> : null}
      <div className="mt-4 mb-8">
        <SupportLine />
      </div>
      <div className="flex w-full flex-col gap-3 desktop:flex-row">
        {/* Full page loads on purpose: they also fix a page file that is gone after a new release */}
        <button type="button" onClick={() => location.reload()} className={`flex-1 ${buttonStyles()}`}>
          Try again
        </button>
        <a href="/" className={`flex-1 ${buttonStyles('secondary')}`}>
          {useHomeLabel()}
        </a>
      </div>
    </StatusPage>
  )
}

function RequestId({ value }: { value: string }) {
  const [message, setMessage] = useState('')

  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setMessage('Request ID copied')
    } catch {
      setMessage('Could not copy. Select the ID and copy it.')
    }
  }

  return (
    <div className="mt-6 w-full">
      <div className="flex flex-col items-center justify-between gap-3 rounded-control border border-tint-5 bg-cool-white px-4 py-2.5 desktop:flex-row desktop:gap-2 desktop:px-3">
        <p className="font-mono text-sm break-all desktop:text-left">
          <span className="font-sans font-medium text-navy-muted">Request ID:</span>{' '}
          <span className="tracking-tight select-all">{value}</span>
        </p>
        <button type="button" aria-label="Copy request ID" onClick={copy} className={buttonStyles('secondary', 'compact')}>
          <Icon name="content_copy" size={18} />
          Copy
        </button>
      </div>
      <p role="status" className="min-h-5 pt-1 text-sm text-navy-muted">
        {message}
      </p>
    </div>
  )
}
