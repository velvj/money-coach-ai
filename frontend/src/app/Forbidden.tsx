import { Link } from 'react-router'

import door from '../assets/3d/door.webp'
import { buttonStyles } from '../components/ui/buttonStyles'
import { StatusPage, useHomeLabel } from './StatusPage'

// S20 403 (Stitch 9c702900)
export function Forbidden() {
  return (
    <StatusPage
      picture={door}
      code="Error 403"
      title="You don't have access to this page"
      text="This page is for a different kind of account."
    >
      <Link to="/" className={`mt-8 ${buttonStyles()}`}>
        {useHomeLabel()}
      </Link>
    </StatusPage>
  )
}
