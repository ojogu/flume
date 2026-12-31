import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Download, Loader2, RotateCcw, X } from 'lucide-react'
import { Button, buttonVariants } from '@/components/ui/button'
import { isActiveStatus, isReadyStatus } from '@/components/web/JobStatus'
import { JobThumbnail } from '@/components/web/JobThumbnail'
import { useElapsedTime } from '@/hooks/useElapsedTime'
import { useJobDownload } from '@/hooks/useJobDownload'
import { getSourceThumbnail, getSourceTitle, retryJob } from '@/lib/jobs'
import { describeJob, describeStepInProgress } from '@/lib/presets'
import { formatFileSize, formatMediaLength, formatRelativeTime } from '@/lib/utils'
import { cancelJobForWeb, type JobDetailResponse } from '@/lib/web'
import { useWebStore } from '@/stores/webStore'

const IMAGE_TYPES = new Set(['jpg', 'jpeg', 'png', 'webp'])

/** The finished file, read from the last completed step so a trim shows its new length. */
export function getOutputFacts(job: JobDetailResponse): { label: string; value: string }[] {
  const last = [...(job.steps ?? [])]
    .sort((a, b) => b.step_index - a.step_index)
    .find((s) => s.status === 'complete')
  const file = last?.output_artifact?.file as { size_bytes?: number; container?: string } | undefined
  const media = last?.output_artifact?.media as
    | { duration_seconds?: number; width?: number; height?: number }
    | undefined

  const container = file?.container?.toLowerCase()
  const facts: { label: string; value: string }[] = []
  if (container) facts.push({ label: 'File type', value: container.toUpperCase() })
  if (file?.size_bytes) facts.push({ label: 'File size', value: formatFileSize(file.size_bytes) })
  if (media?.duration_seconds && !(container && IMAGE_TYPES.has(container))) {
    facts.push({ label: 'Length', value: formatMediaLength(media.duration_seconds) })
  }
  if (media?.width && media.height) {
    facts.push({ label: 'Picture size', value: `${media.width} × ${media.height}` })
  }
  return facts
}

function getSite(job: JobDetailResponse): string | null {
  if (job.source_uri?.startsWith('uploads/')) return 'Your upload'
  try {
    return new URL(job.source_uri ?? '').hostname.replace(/^www\./, '')
  } catch {
    return null
  }
}

function getHeadline(status: string): string {
  if (isReadyStatus(status)) return 'Your file is ready'
  if (status === 'pending') return 'Waiting to start'
  if (status === 'processing') return 'Working on it'
  if (status === 'cancelled') return 'You cancelled this'
  return "This didn't work"
}

interface WebJobViewProps {
  job: JobDetailResponse
  apiKey: string | null
  isAuthenticated: boolean
}

export function WebJobView({ job, apiKey, isAuthenticated }: WebJobViewProps) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const resetUI = useWebStore((s) => s.resetUI)
  const [busy, setBusy] = useState(false)
  const { download, downloading } = useJobDownload(apiKey, job.id)

  const active = isActiveStatus(job.status)
  const ready = isReadyStatus(job.status)
  const failed = job.status === 'failed' || job.status === 'dead'
  const elapsed = useElapsedTime(job.created_at, job.completed_at, active)

  const title = getSourceTitle(job.source_metadata) ?? (getSite(job) === 'Your upload' ? 'Uploaded file' : job.source_uri) ?? 'Your video'
  const site = getSite(job)
  const done = describeJob(job.pipeline_steps, ready)
  const facts = ready ? getOutputFacts(job) : []
  const runningStep = job.steps.find((s) => s.status === 'running')

  const change = async (action: () => Promise<unknown>, failure: string) => {
    if (busy) return
    setBusy(true)
    try {
      await action()
      await queryClient.invalidateQueries({ queryKey: ['web-job', job.id] })
      void queryClient.invalidateQueries({ queryKey: ['web-history'] })
      void queryClient.invalidateQueries({ queryKey: ['web-history-page'] })
    } catch {
      toast.error(failure)
    } finally {
      setBusy(false)
    }
  }

  const startAnother = () => {
    resetUI()
    navigate('/web')
  }

  return (
    <article className="space-y-8">
      <header className="flex flex-col gap-5 sm:flex-row sm:items-center">
        <JobThumbnail
          src={getSourceThumbnail(job.source_metadata)}
          className="w-full rounded-xl sm:w-64"
        />
        <div className="min-w-0 space-y-2">
          <h1 className="text-display text-3xl sm:text-4xl" aria-live="polite">
            {getHeadline(job.status)}
          </h1>
          <p className="break-words text-base font-semibold text-[var(--text-primary)]">{title}</p>
          <p className="text-sm text-[var(--text-muted)]">
            {site ? `${site}, started ` : 'Started '}
            {formatRelativeTime(job.created_at ?? new Date().toISOString())}
          </p>
        </div>
      </header>

      {active && (
        <p className="flex items-center gap-3 text-base text-[var(--text-primary)]">
          <Loader2 className="h-5 w-5 shrink-0 animate-spin text-brand" aria-hidden="true" />
          <span>
            {runningStep ? describeStepInProgress(runningStep.operation) : 'In the queue'}.{' '}
            <span className="tabular-nums text-[var(--text-secondary)]">
              {formatMediaLength(elapsed / 1000)} so far.
            </span>{' '}
            You can leave this page and come back.
          </span>
        </p>
      )}

      {failed && (
        <p className="break-words rounded-xl bg-destructive/10 p-4 text-base text-[var(--text-primary)]" role="alert">
          {job.error ?? 'Something went wrong while making your file.'}
        </p>
      )}

      {job.status === 'cancelled' && (
        <p className="text-base text-[var(--text-secondary)]">
          It doesn't count towards your monthly limit.
        </p>
      )}

      <div className="grid gap-8 sm:grid-cols-2">
        {done.length > 0 && (
          <section className="space-y-2">
            <h2 className="text-lg font-semibold">{ready ? 'What we did' : 'What you asked for'}</h2>
            <ul className="space-y-1 text-base text-[var(--text-secondary)]">
              {done.map((line, i) => (
                <li key={i} className="break-words">{line}</li>
              ))}
            </ul>
          </section>
        )}

        {facts.length > 0 && (
          <section className="space-y-2">
            <h2 className="text-lg font-semibold">Your file</h2>
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-base">
              {facts.map((fact) => (
                <div key={fact.label} className="contents">
                  <dt className="text-[var(--text-secondary)]">{fact.label}</dt>
                  <dd className="tabular-nums text-[var(--text-primary)]">{fact.value}</dd>
                </div>
              ))}
            </dl>
          </section>
        )}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row">
        {ready && (
          <Button size="lg" onClick={download} disabled={downloading}>
            {downloading ? <Loader2 className="animate-spin" /> : <Download />}
            Download
          </Button>
        )}
        {job.status === 'failed' && isAuthenticated && (
          <Button
            size="lg"
            disabled={busy}
            onClick={() => change(() => retryJob(job.id), "It couldn't be restarted. Please try again.")}
          >
            {busy ? <Loader2 className="animate-spin" /> : <RotateCcw />}
            Try again
          </Button>
        )}
        {active && (
          <Button
            size="lg"
            variant="outline"
            disabled={busy}
            onClick={() => change(() => cancelJobForWeb(apiKey, job.id), "It couldn't be cancelled. Please try again.")}
          >
            {busy ? <Loader2 className="animate-spin" /> : <X />}
            Cancel
          </Button>
        )}
        {!active && (
          <Button size="lg" variant="outline" onClick={startAnother}>
            Process another video
          </Button>
        )}
        {failed && isAuthenticated && (
          <Link
            to="/dashboard/support"
            className={buttonVariants({ variant: 'ghost', size: 'lg' })}
          >
            Get help
          </Link>
        )}
      </div>
    </article>
  )
}
