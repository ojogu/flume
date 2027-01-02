import { useWebStore } from '@/stores/webStore'
import { useAuthStore } from '@/stores/authStore'
import { MONTHLY_LIMIT_ANONYMOUS } from '@/lib/web'

export function RateLimitBadge() {
  const { accessToken } = useAuthStore()
  const session = useWebStore((s) => s.session)
  // Authenticated users have a server-side 20/month limit; the badge only
  // reflects the anonymous session counter.
  if (!session || accessToken) return null

  const remaining = session.jobsRemaining
  return (
    <p className="text-sm text-[var(--text-muted)]">
      {remaining === 0
        ? `You've used all ${MONTHLY_LIMIT_ANONYMOUS} free videos this month. Sign in to make more.`
        : `${remaining} of ${MONTHLY_LIMIT_ANONYMOUS} free videos left this month.`}
    </p>
  )
}
