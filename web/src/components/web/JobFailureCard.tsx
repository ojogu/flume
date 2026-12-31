import { AlertCircle, RotateCcw, Home } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button'
import { useWebStore } from '@/stores/webStore'
import type { JobDetailResponse } from '@/lib/web'
import { cn } from '@/lib/utils'

export function JobFailureCard({ job }: { job: JobDetailResponse }) {
  const resetJob = useWebStore((s) => s.resetJob)
  const resetUI = useWebStore((s) => s.resetUI)

  return (
    <div
      className="rounded-xl bg-destructive/10 p-6 space-y-5"
      role="alert"
    >
      <div className="flex items-start gap-3 text-destructive">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
        <div className="min-w-0 space-y-1">
          <h2 className="text-base font-semibold">This didn't work</h2>
          <p className="break-words text-base text-[var(--text-primary)]">
            {job.error ?? 'Something went wrong while making your file.'}
          </p>
        </div>
      </div>


      <div className="flex flex-col sm:flex-row gap-3">
        <button
          onClick={resetJob}
          className={cn(buttonVariants({ variant: 'default'}), 'gap-2')}
        >
          <RotateCcw className="h-4 w-4" />
          Try again
        </button>
        <button
          onClick={resetUI}
          className={cn(buttonVariants({ variant: 'outline'}), 'gap-2')}
        >
          <Home className="h-4 w-4" />
          Start over
        </button>
      </div>
    </div>
  )
}
