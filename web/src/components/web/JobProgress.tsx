import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { CheckCircle, Circle, Loader2, AlertCircle, X } from 'lucide-react'
import { useWebStore } from '@/stores/webStore'
import { cancelJobForWeb, getJobForWeb, type JobDetailResponse } from '@/lib/web'
import { isPlaylistParent } from '@/lib/jobs'
import { JobFailureCard } from '@/components/web/JobFailureCard'
import { JobCancelledCard } from '@/components/web/JobCancelledCard'
import { useElapsedTime } from '@/hooks/useElapsedTime'
import { describeStepInProgress } from '@/lib/presets'
import { cn, formatMediaLength } from '@/lib/utils'
import { Button } from '@/components/ui/button'

function StepStatusIcon({ status }: { status: string }) {
  switch (status) {
    case 'complete':
      return <CheckCircle className="h-4 w-4 text-brand" />
    case 'running':
      return <Loader2 className="h-4 w-4 text-brand animate-spin" />
    case 'failed':
      return <AlertCircle className="h-4 w-4 text-destructive" />
    default:
      return <Circle className="h-4 w-4 text-[var(--text-muted)]" />
  }
}

export function JobProgress() {
  const session = useWebStore((s) => s.session)
  const currentJobId = useWebStore((s) => s.currentJobId)
  const setJobDetail = useWebStore((s) => s.setJobDetail)

  const jobQuery = useQuery<JobDetailResponse>({
    queryKey: ['web-job', currentJobId],
    queryFn: () => getJobForWeb(session?.apiKey ?? null, currentJobId!),
    enabled: Boolean(session && currentJobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      if (status === 'succeeded' || status === 'partial_success' || status === 'failed' || status === 'dead' || status === 'cancelled') return false
      return 2000
    },
  })

  const queryClient = useQueryClient()
  const [cancelling, setCancelling] = useState(false)

  const handleCancel = async () => {
    if (!currentJobId || cancelling) return
    setCancelling(true)
    try {
      const updated = await cancelJobForWeb(session?.apiKey ?? null, currentJobId)
      // show the result right away instead of waiting for the next poll
      queryClient.setQueryData(['web-job', currentJobId], updated)
    } catch {
      toast.error("Couldn't cancel the job. Please try again.")
    } finally {
      setCancelling(false)
    }
  }

  const job = jobQuery.data
  const steps = job?.steps ?? []
  const isRunning = job?.status === 'pending' || job?.status === 'processing'
  const elapsed = useElapsedTime(job?.created_at ?? null, job?.completed_at ?? null, isRunning)
  const completedSteps = steps.filter((s) => s.status === 'complete').length

  // ── Progress engine ────────────────────────────────────────────────────────
  // Backend emits step statuses only (no %, no ETA). Displayed % = real
  // step-completion floor + asymptotic time creep toward a 90% ceiling.
  // Snap to 100% on terminal success.
  const isSucceeded = job?.status === 'succeeded' || job?.status === 'partial_success'
  const isFailed = job?.status === 'failed' || job?.status === 'dead'
  const isCancelled = job?.status === 'cancelled'

  // A playlist parent has no steps of its own — its progress is how many of its
  // videos have finished.
  const isPlaylist = job ? isPlaylistParent(job) : false
  const childTotal = job?.child_count ?? 0
  const childFinished = (job?.children_done ?? 0) + (job?.children_failed ?? 0)

  const [displayPct, setDisplayPct] = useState(5)
  const realPct =
    isPlaylist && childTotal > 0
      ? (childFinished / childTotal) * 100
      : steps.length > 0
        ? (completedSteps / steps.length) * 100
        : 0

  // Reset the creep when step rows are replaced (retry deletes + recreates them)
  const stepIdsKey = steps.map((s) => s.id).join(',')
  const prevStepIdsRef = useRef(stepIdsKey)
  useEffect(() => {
    if (prevStepIdsRef.current !== stepIdsKey) {
      prevStepIdsRef.current = stepIdsKey
      setDisplayPct(5)
    }
  }, [stepIdsKey])

  useEffect(() => {
    if (isSucceeded) {
      setDisplayPct(100)
      return
    }
    if (isFailed || isCancelled) return // freeze in place; failure/cancelled card takes over
    const timer = setInterval(() => {
      setDisplayPct((prev) => {
        if (realPct >= prev) {
          return Math.min(realPct < 90 ? Math.max(realPct, prev + (90 - prev) * 0.02) : realPct, 90)
        }
        return Math.min(90, prev + (90 - prev) * 0.02)
      })
    }, 400)
    return () => clearInterval(timer)
  }, [isSucceeded, isFailed, isCancelled, realPct])

  const progress = displayPct

  useEffect(() => {
    if (job && isSucceeded) {
      setJobDetail(job)
    }
  }, [job, isSucceeded, setJobDetail])

  if (jobQuery.isLoading) {
    return (
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6">
        <div className="flex items-center gap-3">
          <Loader2 className="h-5 w-5 text-brand animate-spin" />
          <span className="text-sm text-[var(--text-secondary)]">Checking on your video…</span>
        </div>
      </div>
    )
  }

  if (jobQuery.isError || !job) {
    return (
      <div className="rounded-xl bg-destructive/10 p-6">
        <p className="text-base text-[var(--text-primary)]">
          We lost touch with this job. Refresh the page to check on it again.
        </p>
      </div>
    )
  }

  if (isFailed) {
    return <JobFailureCard job={job} />
  }

  if (isCancelled) {
    return <JobCancelledCard />
  }

  if (isSucceeded) {
    return null
  }

  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Loader2 className="h-5 w-5 text-brand animate-spin" />
          <h2 className="font-semibold text-[var(--text-primary)]">Working on it</h2>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-sm tabular-nums text-[var(--text-muted)]">
            {formatMediaLength(elapsed / 1000)}
          </span>
          <Button variant="outline" size="sm" onClick={handleCancel} disabled={cancelling}>
            {cancelling ? (
              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
            ) : (
              <X className="h-3 w-3" aria-hidden="true" />
            )}
            {cancelling ? 'Cancelling…' : 'Cancel'}
          </Button>
        </div>
      </div>

      <div className="w-full bg-[var(--bg-subtle)] rounded-full h-2 overflow-hidden">
        <div
          className="progress-fill h-full w-full rounded-full bg-brand"
          style={{ transform: `scaleX(${progress / 100})` }}
        />
      </div>

      {isPlaylist && (
        <p className="text-sm text-[var(--text-secondary)]">
          {childTotal > 0
            ? `${childFinished} of ${childTotal} videos done`
            : 'Getting your videos ready…'}
        </p>
      )}

      <div className="space-y-2">
        {steps.map((step) => (
          <div key={step.id}>
            <div className="flex items-center gap-3">
              <StepStatusIcon status={step.status} />
              <span className={cn(
                'text-sm',
                step.status === 'complete'
                  ? 'text-[var(--text-secondary)]'
                  : step.status === 'running'
                    ? 'text-[var(--text-primary)] font-medium'
                    : step.status === 'failed'
                      ? 'text-destructive'
                      : 'text-[var(--text-muted)]',
              )}>
                {describeStepInProgress(step.operation)}
              </span>
            </div>
            {step.error && (
              <p className="ml-7 mt-1 text-xs text-destructive">{step.error}</p>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
