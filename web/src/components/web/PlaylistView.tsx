import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Pager } from '@/components/web/Pager'
import { HistoryRow, formatFolderCounts } from '@/components/web/HistoryRow'
import { JobStatus, isActiveStatus } from '@/components/web/JobStatus'
import { JobThumbnail } from '@/components/web/JobThumbnail'
import { Button } from '@/components/ui/button'
import { getJobChildren, getSourceThumbnail, getSourceTitle } from '@/lib/jobs'
import { formatRelativeTime } from '@/lib/utils'
import type { JobDetailResponse } from '@/lib/web'

const PER_PAGE = 20

export function PlaylistView({ parent }: { parent: JobDetailResponse }) {
  const [page, setPage] = useState(1)

  const { data, isLoading, isError, isFetching, refetch } = useQuery({
    queryKey: ['web-folder-children', parent.id, page],
    queryFn: () => getJobChildren(parent.id, page, PER_PAGE),
    refetchInterval: (query) => {
      const childActive = (query.state.data?.jobs ?? []).some((j) => isActiveStatus(j.status))
      return isActiveStatus(parent.status) || childActive ? 5000 : false
    },
  })

  const children = data?.jobs ?? []
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PER_PAGE)) : 1

  // Old playlists have no saved title or thumbnail, so borrow the first video's (page 1 only).
  const firstChild = page === 1 ? children[0] : undefined
  const title =
    getSourceTitle(parent.source_metadata) ?? getSourceTitle(firstChild?.source_metadata) ?? 'Playlist'
  const thumbnail =
    getSourceThumbnail(parent.source_metadata) ?? getSourceThumbnail(firstChild?.source_metadata)

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center gap-4">
        <JobThumbnail isFolder src={thumbnail} className="w-28" />
        <div className="min-w-0 flex-1 basis-48 space-y-1">
          <h1 className="text-display break-words text-2xl sm:text-3xl">{title}</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            {formatFolderCounts({
              child_count: parent.child_count,
              children_done: parent.children_done,
              children_failed: parent.children_failed,
              source_metadata: parent.source_metadata,
            })}
            . Started {formatRelativeTime(parent.created_at ?? new Date().toISOString())}.
          </p>
        </div>
        <JobStatus status={parent.status} />
      </header>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-20 animate-pulse rounded-xl bg-[var(--bg-subtle)]" />
          ))}
        </div>
      ) : isError ? (
        <div className="space-y-3 rounded-xl bg-destructive/10 p-6">
          <p>The videos in this playlist didn't load.</p>
          <Button variant="outline" onClick={() => refetch()}>Try again</Button>
        </div>
      ) : children.length === 0 ? (
        <p className="rounded-xl bg-[var(--bg-subtle)] p-6 text-[var(--text-secondary)]">
          {isActiveStatus(parent.status) ? 'Getting your videos ready…' : 'This playlist has no videos.'}
        </p>
      ) : (
        <div className="divide-y divide-[var(--border-subtle)] overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)]">
          {children.map((job) => (
            <HistoryRow key={job.id} job={job} apiKey={null} />
          ))}
        </div>
      )}

      <Pager page={page} totalPages={totalPages} busy={isFetching} onChange={setPage} />
    </div>
  )
}
