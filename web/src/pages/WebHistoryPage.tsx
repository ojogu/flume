import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { HistoryRow } from '@/components/web/HistoryRow'
import { isActiveStatus } from '@/components/web/JobStatus'
import { Pager } from '@/components/web/Pager'
import { WebLayout } from '@/components/web/WebLayout'
import { Button, buttonVariants } from '@/components/ui/button'
import { useAuthStore } from '@/stores/authStore'
import { getJobs } from '@/lib/jobs'

const PER_PAGE = 20

export function WebHistoryPage() {
  const { accessToken } = useAuthStore()
  const [page, setPage] = useState(1)

  const { data, isLoading, isError, isFetching, refetch } = useQuery({
    queryKey: ['web-history-page', page],
    queryFn: () => getJobs({ origin: 'web', page, per_page: PER_PAGE, top_level: true }),
    enabled: !!accessToken,
    refetchInterval: (query) =>
      (query.state.data?.jobs ?? []).some((j) => isActiveStatus(j.status)) ? 5000 : false,
  })

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PER_PAGE)) : 1
  const jobs = data?.jobs ?? []

  return (
    <WebLayout>
      <Link
        to="/web"
        className="mb-6 inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to Flume Web
      </Link>

      <h1 className="text-display text-3xl sm:text-4xl">Your videos</h1>

      {!accessToken ? (
        <div className="mt-3 space-y-4">
          <p className="text-[var(--text-secondary)]">Sign in to see everything you've made with Flume Web.</p>
          <Link to="/login?returnTo=/web/history" className={buttonVariants()}>
            Sign in
          </Link>
        </div>
      ) : (
        <div className="mt-3 space-y-6">
          <p className="text-[var(--text-secondary)]">
            Open one to see what was done to it, or download it again.
          </p>

          {isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-20 animate-pulse rounded-xl bg-[var(--bg-subtle)]" />
              ))}
            </div>
          ) : isError ? (
            <div className="space-y-3 rounded-xl bg-destructive/10 p-6">
              <p>Your videos didn't load.</p>
              <Button variant="outline" onClick={() => refetch()}>Try again</Button>
            </div>
          ) : jobs.length === 0 ? (
            <div className="space-y-4 rounded-xl bg-[var(--bg-subtle)] p-6">
              <p>You haven't made anything yet. Your first video will show up here.</p>
              <Link to="/web" className={buttonVariants()}>Start with a video</Link>
            </div>
          ) : (
            <div className="divide-y divide-[var(--border-subtle)] overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)]">
              {jobs.map((job) => (
                <HistoryRow key={job.id} job={job} apiKey={null} />
              ))}
            </div>
          )}

          <Pager page={page} totalPages={totalPages} busy={isFetching} onChange={setPage} />
        </div>
      )}
    </WebLayout>
  )
}
