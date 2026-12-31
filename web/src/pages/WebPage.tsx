import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Loader2 } from 'lucide-react'
import { WebLayout } from '@/components/web/WebLayout'
import { SourceInput } from '@/components/web/SourceInput'
import { PresetPicker } from '@/components/web/PresetPicker'
import { PresetParams } from '@/components/web/PresetParams'
import { RateLimitBadge } from '@/components/web/RateLimitBadge'
import { JobSourceCard } from '@/components/web/JobSourceCard'
import { JobProgress } from '@/components/web/JobProgress'
import { JobResult } from '@/components/web/JobResult'
import { HistoryRow } from '@/components/web/HistoryRow'
import { LoginBenefit } from '@/components/web/LoginBenefit'
import { ActiveJobBanner } from '@/components/web/ActiveJobBanner'
import { useWebStore } from '@/stores/webStore'
import { useAuthStore } from '@/stores/authStore'
import { submitJob, submitJobAuth, ApiError } from '@/lib/web'
import { getJobs, type Job } from '@/lib/jobs'
import { getOperation, validateRequiredParams, getDefaultParams } from '@/lib/presets'
import { Button } from '@/components/ui/button'

function HistorySection({ isAuthenticated }: { isAuthenticated: boolean }) {
  const session = useWebStore((s) => s.session)
  const { data, isLoading } = useQuery({
    queryKey: ['web-history'],
    queryFn: () => getJobs({ origin: 'web', per_page: 10, top_level: true }),
    enabled: isAuthenticated,
  })

  if (!isAuthenticated) return <LoginBenefit />

  if (isLoading) {
    return (
      <div className="space-y-3">
        <div className="h-4 w-32 animate-pulse rounded bg-[var(--bg-subtle)]" />
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="h-14 animate-pulse rounded-xl bg-[var(--bg-subtle)]" />
        ))}
      </div>
    )
  }

  const jobs = data?.jobs ?? []
  if (jobs.length === 0) return null

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Recent videos</h2>
        <Link
          to="/web/history"
          className="inline-flex min-h-11 items-center text-sm font-semibold text-brand hover:underline"
        >
          See all
        </Link>
      </div>
      <div className="divide-y divide-[var(--border-subtle)] overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)]">
        {jobs.map((job: Job) => (
          <HistoryRow key={job.id} job={job} apiKey={session?.apiKey ?? null} />
        ))}
      </div>
    </div>
  )
}

export function WebPage() {
  const {
    session,
    initSession,
    resetForm,
    selectPreset,
    setSourceType,
    setSourceUri,
    sourceUri,
    selectedPreset,
    presetParams,
    currentJobId,
    jobDetail,
    error,
    isSubmitting,
    setSubmitting,
    setError,
    setJobId,
    decrementJobsRemaining,
  } = useWebStore()

  const { accessToken } = useAuthStore()
  const isAuthenticated = !!accessToken

  const [validationErrors, setValidationErrors] = useState<string[]>([])

  // The landing page can hand over a link (router state) and an operation (?do=trim).
  const [searchParams] = useSearchParams()
  const requestedOperation = searchParams.get('do')
  const location = useLocation()
  const requestedLink = (location.state as { link?: string } | null)?.link

  useEffect(() => {
    resetForm()
    if (requestedLink) {
      setSourceType('url')
      setSourceUri(requestedLink)
    }
    if (requestedOperation && getOperation(requestedOperation)) selectPreset(requestedOperation)
    initSession().catch(() =>
      setError("We couldn't reach Flume. Check your connection and reload the page."),
    )
  }, [
    resetForm,
    initSession,
    selectPreset,
    setSourceType,
    setSourceUri,
    setError,
    requestedLink,
    requestedOperation,
  ])

  const operation = selectedPreset ? getOperation(selectedPreset) : undefined
  const isJoin = selectedPreset === 'join'
  const clips = (presetParams.clips as unknown[]) ?? []
  const clipsReady =
    Array.isArray(clips) && clips.filter((c) => typeof c === 'string' && c.trim().length > 0).length >= 2
  const sourceReady = isJoin ? clipsReady : Boolean(sourceUri)

  const canSubmit = session && selectedPreset && sourceReady && !isSubmitting && !currentJobId && !jobDetail

  const handleSubmit = async () => {
    if (!session || !selectedPreset) return

    const op = getOperation(selectedPreset)
    if (!op) return

    const errors = validateRequiredParams(op, presetParams)
    if (errors.length > 0) {
      setValidationErrors(errors)
      return
    }
    setValidationErrors([])

    const isDownload = selectedPreset === 'download'

    setSubmitting(true)
    setError(null)

    try {
      const sourceType: 'audio' | 'video' = op.inputTypes.includes('audio') && !op.inputTypes.includes('video') ? 'audio' : 'video'
      const payload = {
        source: {
          type: sourceType,
          uri: isJoin ? null : sourceUri,
        },
        pipeline: isDownload ? [] : [{ operation: selectedPreset, params: { ...getDefaultParams(op), ...presetParams } }],
      }
      const job = isAuthenticated
        ? await submitJobAuth(payload)
        : await submitJob(session.apiKey, payload)
      setJobId(job.id)
      if (!isAuthenticated) {
        decrementJobsRemaining()
      }
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.errorCode === 'monthly_limit_reached') {
          if (!isAuthenticated) {
            toast.error("You've used your free videos for this month", {
              description: 'Sign in to make 20 a month.',
              action: {
                label: 'Sign in',
                onClick: () => { window.location.href = '/login?returnTo=/web' },
              },
            })
          }
          setError(err.message)
        } else {
          setError(err.message)
        }
      } else {
        setError("We couldn't start this. Check your connection and try again.")
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <WebLayout>
      <div className="space-y-10">
        <header className="space-y-3">
          <h1 className="text-display text-3xl sm:text-5xl">
            Trim, <span className="word-narrow">shrink</span> or{' '}
            <span className="word-wide">resize</span> a video
          </h1>
          <p className="text-lg text-[var(--text-secondary)]">
            Add your video, choose what to do with it, then download the result.
          </p>
          <RateLimitBadge />
        </header>

        {!currentJobId && !jobDetail && (
          <>
            <ActiveJobBanner />

            <section aria-label="Your video">
              <SourceInput />
            </section>

            <section className="space-y-4">
              <h2 className="text-lg font-semibold">What should we do with it?</h2>
              <PresetPicker />
            </section>

            {operation && (
              <section className="space-y-5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6">
                <h2 className="text-lg font-semibold">{operation.label}</h2>
                <PresetParams />

                {(validationErrors.length > 0 || error) && (
                  <div className="space-y-1 rounded-lg bg-destructive/10 p-4" role="alert">
                    {validationErrors.map((err) => (
                      <p key={err}>{err}</p>
                    ))}
                    {error && <p>{error}</p>}
                  </div>
                )}

                <div className="space-y-2">
                  <Button size="lg" className="w-full" onClick={handleSubmit} disabled={!canSubmit}>
                    {isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
                    {isSubmitting ? 'Starting…' : 'Make my file'}
                  </Button>
                  {!sourceReady && (
                    <p className="text-sm text-[var(--text-secondary)]">
                      {isJoin ? 'Add at least two clips first.' : 'Add a video link or a file first.'}
                    </p>
                  )}
                </div>
              </section>
            )}

            {error && !operation && (
              <p className="rounded-xl bg-destructive/10 p-4" role="alert">{error}</p>
            )}

            <HistorySection isAuthenticated={isAuthenticated} />
          </>
        )}

        {currentJobId && !jobDetail && (
          <div className="space-y-4">
            <JobSourceCard />
            <JobProgress />
          </div>
        )}
        {jobDetail && <JobResult />}
      </div>
    </WebLayout>
  )
}
