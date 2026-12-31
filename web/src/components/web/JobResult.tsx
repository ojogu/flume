import { Link } from 'react-router-dom'
import { Download, Loader2 } from 'lucide-react'
import { Button, buttonVariants } from '@/components/ui/button'
import { getOutputFacts } from '@/components/web/WebJobView'
import { useJobDownload } from '@/hooks/useJobDownload'
import { getSourceTitle, isPlaylistParent } from '@/lib/jobs'
import type { JobDetailResponse } from '@/lib/web'
import { useWebStore } from '@/stores/webStore'

export function JobResult() {
  const jobDetail = useWebStore((s) => s.jobDetail)
  return jobDetail ? <Result job={jobDetail} /> : null
}

function Result({ job }: { job: JobDetailResponse }) {
  const session = useWebStore((s) => s.session)
  const resetUI = useWebStore((s) => s.resetUI)
  const { download, downloading } = useJobDownload(session?.apiKey ?? null, job.id)

  // A playlist has no single file. Its videos are downloaded from its own page.
  const isPlaylist = isPlaylistParent(job)
  const title = getSourceTitle(job.source_metadata)
  const total = job.child_count ?? null
  const failed = job.children_failed ?? 0

  const summary = isPlaylist
    ? total !== null &&
      `${total} ${total === 1 ? 'video' : 'videos'}${failed > 0 ? `, ${failed} failed` : ''}`
    : getOutputFacts(job)
        .map((fact) => fact.value)
        .join(', ')

  return (
    <section className="space-y-5 rounded-xl bg-[var(--brand-light)] p-6" role="status">
      <div className="space-y-1">
        <h2 className="text-display text-2xl">
          {isPlaylist ? 'Your playlist is ready' : 'Your file is ready'}
        </h2>
        {title && <p className="break-words font-semibold">{title}</p>}
        {summary && <p className="text-[var(--text-secondary)]">{summary}</p>}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row">
        {isPlaylist ? (
          <Link to={`/web/history/${job.id}`} className={buttonVariants({ size: 'lg' })}>
            See the videos
          </Link>
        ) : (
          <>
            <Button size="lg" onClick={download} disabled={downloading}>
              {downloading ? <Loader2 className="animate-spin" /> : <Download />}
              Download
            </Button>
            <Link
              to={`/web/history/${job.id}`}
              className={buttonVariants({ variant: 'outline', size: 'lg' })}
            >
              See details
            </Link>
          </>
        )}
        <Button variant="outline" size="lg" onClick={resetUI}>
          Process another video
        </Button>
      </div>
    </section>
  )
}
