import { Link } from 'react-router'

import compass from '../assets/3d/compass.webp'
import { buttonStyles } from '../components/ui/buttonStyles'
import { StatusPage, useHomeLabel } from './StatusPage'

// S20 404 (Stitch cb08899a)
export function NotFound() {
  return (
    <StatusPage
      picture={compass}
      code="Error 404"
      title="We can't find that page"
      text="The link may be old or typed wrongly."
    >
      <Link to="/" className={`mt-8 ${buttonStyles()}`}>
        {useHomeLabel()}
      </Link>
    </StatusPage>
  )
}
