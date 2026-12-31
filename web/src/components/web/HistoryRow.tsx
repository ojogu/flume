import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight, Download, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { JobStatus, isReadyStatus } from '@/components/web/JobStatus'
import { JobThumbnail } from '@/components/web/JobThumbnail'
import { useJobDownload } from '@/hooks/useJobDownload'
import {
  getJobChildren,
  getSourceThumbnail,
  getSourceTitle,
  isPlaylistParent,
  type Job,
} from '@/lib/jobs'
import { describeJob } from '@/lib/presets'
import { formatRelativeTime } from '@/lib/utils'

const ROW = 'flex items-center gap-1 pr-2 transition-colors hover:bg-[var(--bg-subtle)]'
const ROW_LINK =
  'flex min-w-0 flex-1 items-center gap-3 rounded-lg px-4 py-3 outline-none focus-visible:outline-2 focus-visible:outline-solid focus-visible:-outline-offset-2 focus-visible:outline-ring'

/** "12 videos, 9 ready, 1 failed" for a playlist. */
export function formatFolderCounts(
  job: Pick<Job, 'child_count' | 'children_done' | 'children_failed' | 'source_metadata'>,
): string {
  const playlist = job.source_metadata?.playlist as { selected_count?: number } | undefined
  const total = job.child_count ?? playlist?.selected_count ?? null
  if (total === null) return 'Playlist'
  const parts = [`${total} ${total === 1 ? 'video' : 'videos'}`]
  if (job.children_done != null) parts.push(`${job.children_done} ready`)
  if (job.children_failed) parts.push(`${job.children_failed} failed`)
  return parts.join(', ')
}

interface HistoryRowProps {
  job: Job
  apiKey: string | null
}

/** One job in a list. The row opens the job; a finished file also has its own download button. */
export function HistoryRow({ job, apiKey }: HistoryRowProps) {
  // A playlist parent is a folder, never a downloadable file.
  if (isPlaylistParent(job)) return <FolderRow job={job} />
  return <VideoRow job={job} apiKey={apiKey} />
}

function FolderRow({ job }: { job: Job }) {
  const ownThumbnail = getSourceThumbnail(job.source_metadata)
  const ownTitle = getSourceTitle(job.source_metadata)

  // Playlists created before folders existed have no saved title or thumbnail,
  // so borrow the first video's.
  const { data: firstChild } = useQuery({
    queryKey: ['web-folder-first-child', job.id],
    queryFn: () => getJobChildren(job.id, 1, 1),
    enabled: !ownThumbnail || !ownTitle,
    staleTime: 60_000,
    select: (res) => res.jobs[0],
  })

  const title = ownTitle ?? getSourceTitle(firstChild?.source_metadata) ?? 'Playlist'

  return (
    <div className={ROW}>
      <Link to={`/web/history/${job.id}`} className={ROW_LINK}>
        <JobThumbnail
          isFolder
          src={ownThumbnail ?? getSourceThumbnail(firstChild?.source_metadata)}
          className="w-[72px]"
        />
        <RowText
          title={title}
          detail={formatFolderCounts(job)}
          createdAt={job.created_at}
          status={job.status}
        />
      </Link>
      <OpenHint />
    </div>
  )
}

function VideoRow({ job, apiKey }: HistoryRowProps) {
  const { download, downloading } = useJobDownload(apiKey, job.id)
  const title = getSourceTitle(job.source_metadata) ?? job.source_uri ?? 'Untitled'

  return (
    <div className={ROW}>
      <Link to={`/web/history/${job.id}`} className={ROW_LINK}>
        <JobThumbnail src={getSourceThumbnail(job.source_metadata)} className="w-[72px]" />
        <RowText
          title={title}
          detail={describeJob(job.pipeline_steps, isReadyStatus(job.status)).join(', then ')}
          createdAt={job.created_at}
          status={job.status}
        />
      </Link>
      {isReadyStatus(job.status) ? (
        <Button
          variant="ghost"
          size="icon"
          onClick={download}
          disabled={downloading}
          aria-label={`Download ${title}`}
        >
          {downloading ? (
            <Loader2 className="animate-spin" aria-hidden="true" />
          ) : (
            <Download aria-hidden="true" />
          )}
        </Button>
      ) : (
        <OpenHint />
      )}
    </div>
  )
}

function RowText({
  title,
  detail,
  createdAt,
  status,
}: {
  title: string
  detail: string
  createdAt: string
  status: string
}) {
  return (
    <>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-[var(--text-primary)]">{title}</p>
        <p className="truncate text-sm text-[var(--text-secondary)]">{detail}</p>
        <div className="mt-1 flex items-center gap-2 sm:mt-0">
          <span className="sm:hidden">
            <JobStatus status={status} />
          </span>
          <span className="text-xs text-[var(--text-muted)]">{formatRelativeTime(createdAt)}</span>
        </div>
      </div>
      <span className="hidden sm:block">
        <JobStatus status={status} />
      </span>
    </>
  )
}

function OpenHint() {
  return (
    <span className="flex size-11 shrink-0 items-center justify-center" aria-hidden="true">
      <ChevronRight className="h-4 w-4 text-[var(--text-muted)]" />
    </span>
  )
}
