import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { Button, buttonVariants } from '@/components/ui/button'
import { PlaylistView } from '@/components/web/PlaylistView'
import { WebJobView } from '@/components/web/WebJobView'
import { WebLayout } from '@/components/web/WebLayout'
import { isActiveStatus } from '@/components/web/JobStatus'
import { isPlaylistParent } from '@/lib/jobs'
import { ApiClientError } from '@/lib/api'
import { ApiError, getJobForWeb } from '@/lib/web'
import { useAuthStore } from '@/stores/authStore'
import { useWebStore } from '@/stores/webStore'

const isMissing = (error: unknown) =>
  (error instanceof ApiError || error instanceof ApiClientError) &&
  [403, 404, 422].includes(error.statusCode)

/** One web job. A playlist opens as a list of its videos, anything else as a single file. */
export function WebJobPage() {
  const { jobId = '' } = useParams<{ jobId: string }>()
  const isAuthenticated = useAuthStore((s) => !!s.accessToken)
  const session = useWebStore((s) => s.session)
  const initSession = useWebStore((s) => s.initSession)
  const [sessionFailed, setSessionFailed] = useState(false)

  // Signed-out visitors can still open jobs started in this browser.
  useEffect(() => {
    if (isAuthenticated || session) return
    initSession().catch(() => setSessionFailed(true))
  }, [isAuthenticated, session, initSession])

  const { data: job, error, isError, refetch } = useQuery({
    queryKey: ['web-job', jobId],
    queryFn: () => getJobForWeb(session?.apiKey ?? null, jobId),
    enabled: !!jobId && (isAuthenticated || !!session),
    retry: (count, err) => !isMissing(err) && count < 1,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status && isActiveStatus(status) ? 2000 : false
    },
  })

  const back = job?.parent_job_id
    ? { to: `/web/history/${job.parent_job_id}`, label: 'Back to the playlist' }
    : isAuthenticated
      ? { to: '/web/history', label: 'All your videos' }
      : { to: '/web', label: 'Back to Flume Web' }

  const signIn = (
    <Link to={`/login?returnTo=/web/history/${jobId}`} className={buttonVariants()}>
      Sign in
    </Link>
  )

  let body
  if (job && isPlaylistParent(job)) {
    body = isAuthenticated ? (
      <PlaylistView key={job.id} parent={job} />
    ) : (
      <Message title="Sign in to open this playlist" text="Playlists are saved to your account.">
        {signIn}
      </Message>
    )
  } else if (job) {
    body = (
      <WebJobView
        key={job.id}
        job={job}
        apiKey={session?.apiKey ?? null}
        isAuthenticated={isAuthenticated}
      />
    )
  } else if (isError && isMissing(error)) {
    body = isAuthenticated ? (
      <Message
        title="We can't find this video"
        text="The link may be wrong, or it was made with a different account."
      />
    ) : (
      <Message
        title="We can't find this video here"
        text="It may belong to an account. Sign in to look for it."
      >
        {signIn}
      </Message>
    )
  } else if (isError || sessionFailed) {
    body = (
      <Message title="This page didn't load" text="Check your connection, then try again.">
        <Button onClick={() => (sessionFailed ? window.location.reload() : void refetch())}>
          Try again
        </Button>
      </Message>
    )
  } else {
    body = (
      <div className="flex flex-col gap-5 sm:flex-row" aria-busy="true">
        <h1 className="sr-only">Loading your video</h1>
        <div className="aspect-video w-full animate-pulse rounded-xl bg-[var(--bg-subtle)] sm:w-64" />
        <div className="flex-1 space-y-2">
          <div className="h-8 w-3/4 animate-pulse rounded bg-[var(--bg-subtle)] sm:h-10" />
          <div className="h-6 w-full animate-pulse rounded bg-[var(--bg-subtle)]" />
          <div className="h-5 w-1/2 animate-pulse rounded bg-[var(--bg-subtle)]" />
        </div>
      </div>
    )
  }

  return (
    <WebLayout>
      <Link
        to={back.to}
        className="mb-6 inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        {back.label}
      </Link>
      {body}
    </WebLayout>
  )
}

function Message({
  title,
  text,
  children,
}: {
  title: string
  text: string
  children?: React.ReactNode
}) {
  return (
    <div className="space-y-4">
      <h1 className="text-display text-3xl">{title}</h1>
      <p className="text-[var(--text-secondary)]">{text}</p>
      {children}
    </div>
  )
}
