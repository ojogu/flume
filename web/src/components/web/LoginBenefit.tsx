import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button'
import { MONTHLY_LIMIT_ANONYMOUS, MONTHLY_LIMIT_AUTHENTICATED } from '@/lib/web'

export function LoginBenefit() {
  return (
    <div className="flex flex-col gap-4 rounded-xl bg-[var(--bg-subtle)] p-6 sm:flex-row sm:items-center sm:justify-between">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold">Keep your videos</h2>
        <p className="text-[var(--text-secondary)]">
          Sign in to find and download them later on any device. You also get{' '}
          {MONTHLY_LIMIT_AUTHENTICATED} videos a month instead of {MONTHLY_LIMIT_ANONYMOUS}.
        </p>
      </div>
      <Link
        to="/login?returnTo=/web"
        className={buttonVariants({ variant: 'outline' })}
      >
        Sign in
      </Link>
    </div>
  )
}
