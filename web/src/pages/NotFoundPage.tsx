import { Link } from 'react-router-dom'
import { StatusPage } from '@/components/common/StatusPage'
import { buttonVariants } from '@/components/ui/button'

export function NotFoundPage() {
  return (
    <StatusPage
      title="This page was cut"
      text="There is nothing at this address. The link may be old or mistyped."
    >
      <Link to="/" className={buttonVariants({ size: 'lg' })}>
        Go to the home page
      </Link>
      <Link to="/web" className={buttonVariants({ variant: 'outline', size: 'lg' })}>
        Open Flume Web
      </Link>
    </StatusPage>
  )
}
