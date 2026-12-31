import { useRouteError } from 'react-router-dom'
import { StatusPage } from '@/components/common/StatusPage'
import { Button, buttonVariants } from '@/components/ui/button'

export function ErrorPage() {
  const error = useRouteError()
  console.error('Caught by ErrorPage:', error)

  return (
    <StatusPage
      title="This page broke"
      text="It's our fault, not yours. Any video you started is still being worked on."
    >
      <Button size="lg" onClick={() => window.location.reload()}>
        Reload the page
      </Button>
      <a
        href="mailto:support@ojogulabs.xyz"
        className={buttonVariants({ variant: 'outline', size: 'lg' })}
      >
        Email support
      </a>
    </StatusPage>
  )
}
