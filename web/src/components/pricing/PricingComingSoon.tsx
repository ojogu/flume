import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button'
import { MONTHLY_LIMIT_ANONYMOUS, MONTHLY_LIMIT_AUTHENTICATED } from '@/lib/web'

export function PricingComingSoon() {
  return (
    <section className="mx-auto max-w-6xl space-y-5 px-4 py-16 sm:px-6 sm:py-24 lg:px-8">
      <h1 className="text-display max-w-3xl text-4xl sm:text-5xl">Flume Web is free for now</h1>
      <p className="max-w-prose text-lg text-[var(--text-secondary)]">
        You can make {MONTHLY_LIMIT_ANONYMOUS} videos a month without an account, or{' '}
        {MONTHLY_LIMIT_AUTHENTICATED} when you sign in. Paid plans are not decided yet. If you need
        more, write to us.
      </p>
      <div className="flex flex-col gap-3 pt-2 sm:flex-row">
        <Link to="/web" className={buttonVariants({ size: 'lg' })}>
          Start with a video
        </Link>
        <a
          href="mailto:support@ojogulabs.xyz"
          className={buttonVariants({ variant: 'outline', size: 'lg' })}
        >
          Email us
        </a>
      </div>
    </section>
  )
}
