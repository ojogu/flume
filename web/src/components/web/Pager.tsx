import { Button } from '@/components/ui/button'

interface PagerProps {
  page: number
  totalPages: number
  busy: boolean
  onChange: (page: number) => void
}

export function Pager({ page, totalPages, busy, onChange }: PagerProps) {
  if (totalPages <= 1) return null
  return (
    <nav className="flex items-center justify-between" aria-label="Pages">
      <p className="text-sm tabular-nums text-[var(--text-secondary)]">
        Page {page} of {totalPages}
      </p>
      <div className="flex gap-2">
        <Button variant="outline" disabled={page === 1 || busy} onClick={() => onChange(page - 1)}>
          Previous
        </Button>
        <Button variant="outline" disabled={page >= totalPages || busy} onClick={() => onChange(page + 1)}>
          Next
        </Button>
      </div>
    </nav>
  )
}
