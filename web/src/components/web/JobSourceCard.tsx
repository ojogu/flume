import { useQuery } from '@tanstack/react-query'
import { useWebStore } from '@/stores/webStore'
import { getJobForWeb, type JobDetailResponse } from '@/lib/web'
import { getSourceThumbnail } from '@/lib/jobs'
import { JobThumbnail } from '@/components/web/JobThumbnail'

function getHostname(uri: string): string | null {
  try {
    return new URL(uri).hostname.replace(/^www\./, '')
  } catch {
    return null
  }
}

function getSourceMeta(meta: Record<string, unknown> | null) {
  if (!meta || typeof meta !== 'object') return null
  const source = meta.source as Record<string, unknown> | undefined
  return source ?? null
}

export function JobSourceCard() {
  const session = useWebStore((s) => s.session)
  const currentJobId = useWebStore((s) => s.currentJobId)
  const uploadedFile = useWebStore((s) => s.uploadedFile)
  const sourceUri = useWebStore((s) => s.sourceUri)

  const { data: job } = useQuery<JobDetailResponse>({
    queryKey: ['web-job', currentJobId],
    queryFn: () => getJobForWeb(session?.apiKey ?? null, currentJobId!),
    enabled: Boolean(session && currentJobId),
  })

  const meta = getSourceMeta(job?.source_metadata ?? null)
  const title = (meta?.title as string) ?? uploadedFile?.name ?? sourceUri ?? null
  const platform = (meta?.platform as string) ?? null


  const hostname = !platform && sourceUri ? getHostname(sourceUri) : null
  const subtitle = platform ?? hostname ?? null

  const isInitialLoading = !job && Boolean(currentJobId)

  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 flex gap-4 items-center">
      <JobThumbnail src={getSourceThumbnail(job?.source_metadata ?? null)} className="w-24" />

      {/* Title + subtitle — always visible */}
      <div className="min-w-0 flex-1">
        {isInitialLoading && !title ? (
          <div className="space-y-2">
            <div className="h-4 w-3/4 animate-pulse rounded bg-[var(--bg-subtle)]" />
            <div className="h-3 w-1/3 animate-pulse rounded bg-[var(--bg-subtle)]" />
          </div>
        ) : (
          <>
            <h2 className="truncate text-sm font-medium text-[var(--text-primary)]">
              {title ?? 'Getting your video…'}
            </h2>
            {subtitle && (
              <p className="truncate text-xs capitalize text-[var(--text-muted)]">
                {subtitle}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}
