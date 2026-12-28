import { Link, useSearchParams } from 'react-router'

import hourglass from '../assets/3d/hourglass.webp'
import { SupportLine } from '../components/SupportLine'
import { buttonStyles } from '../components/ui/buttonStyles'
import { withReturn } from '../lib/returnPath'
import { StatusPage } from './StatusPage'

// S20 session expired (Stitch e58e1b26); `return` brings the user back after login (PRD J7)
export function SessionEnded() {
  const [params] = useSearchParams()
  return (
    <StatusPage
      picture={hourglass}
      title="Your session has ended"
      text="For your safety we logged you out. Log in again and we will bring you back to the page you were on."
    >
      <Link to={withReturn('/login', params.get('return'))} className={`mt-8 ${buttonStyles()}`}>
        Log in again
      </Link>
    </StatusPage>
  )
}

// The same page's "disabled" state (PRD BR-A7, SR4)
export function AccountDisabled() {
  return (
    <StatusPage
      picture={hourglass}
      title="This account is disabled"
      text="Your account has been disabled by an admin. You can't log in until it is enabled again."
    >
      <div className="mt-4 mb-8">
        <SupportLine />
      </div>
      <Link to="/login" className={buttonStyles()}>
        Back to log in
      </Link>
    </StatusPage>
  )
}
