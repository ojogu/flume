import { cn } from '@/lib/utils'

const STATUS: Record<string, { label: string; className: string }> = {
  pending: { label: 'Waiting', className: 'bg-[var(--bg-subtle)] text-[var(--text-secondary)]' },
  processing: { label: 'Working', className: 'bg-[var(--bg-subtle)] text-[var(--text-primary)]' },
  succeeded: { label: 'Ready', className: 'bg-[var(--brand-light)] text-brand' },
  partial_success: { label: 'Partly ready', className: 'bg-[var(--brand-light)] text-brand' },
  failed: { label: 'Failed', className: 'bg-destructive/10 text-destructive' },
  dead: { label: 'Failed', className: 'bg-destructive/10 text-destructive' },
  cancelled: { label: 'Cancelled', className: 'bg-[var(--bg-subtle)] text-[var(--text-secondary)]' },
}

export const isActiveStatus = (status: string) => status === 'pending' || status === 'processing'

export const isReadyStatus = (status: string) =>
  status === 'succeeded' || status === 'partial_success'

/** Job status in everyday words. Always text, never colour alone. */
export function JobStatus({ status }: { status: string }) {
  const { label, className } = STATUS[status] ?? STATUS.pending
  return (
    <span className={cn('shrink-0 rounded-md px-2 py-1 text-xs font-semibold', className)}>
      {label}
    </span>
  )
}
