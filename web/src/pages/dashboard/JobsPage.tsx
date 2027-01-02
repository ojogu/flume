import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Copy, Check, RefreshCcw, Inbox, ArrowRight } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from '@/components/ui/table'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue
} from '@/components/ui/select'
import { getJobs, getJobCounts, Job } from '@/lib/jobs'
import { formatRelativeTime, cn } from '@/lib/utils'
import { useApiStore } from '@/stores/apiStore'

export function JobsPage() {
  const { activeApiKey } = useApiStore()
  const [searchParams, setSearchParams] = useSearchParams()
  const [copiedId, setCopiedId] = useState<string | null>(null)

  const status = searchParams.get('status') || 'all'
  const page = parseInt(searchParams.get('page') || '1', 10)

  const setStatus = (v: string) => {
    setSearchParams((prev) => {
      prev.set('status', v)
      prev.set('page', '1')
      return prev
    })
  }

  const setPage = (p: number) => {
    setSearchParams((prev) => {
      prev.set('page', String(p))
      return prev
    })
  }

  const { data, isLoading, isError, error, isFetching, refetch } = useQuery({
    queryKey: ['jobs', activeApiKey, status, page],
    queryFn: () => getJobs({
      status: status === 'all' ? undefined : status,
      api_key_id: activeApiKey || undefined,
      page,
      per_page: 20
    }),
    refetchInterval: 5000,
  })

  const { data: counts } = useQuery({
    queryKey: ['job-counts', activeApiKey],
    queryFn: () => getJobCounts(activeApiKey || undefined),
  })

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
    setCopiedId(text)
    setTimeout(() => setCopiedId(null), 2000)
  }

  const getStatusVariant = (status: Job['status']) => {
    switch (status) {
      case 'succeeded': return 'default'
      case 'failed': return 'destructive'
      case 'dead': return 'destructive'
      case 'processing': return 'secondary'
      case 'pending': return 'outline'
      case 'partial_success': return 'secondary'
      case 'cancelled': return 'outline'
      default: return 'outline'
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <h1 className="text-display text-3xl text-[var(--text-primary)]">Jobs</h1>
          <button
            onClick={() => refetch()}
            className={cn(
              "flex items-center gap-2 px-2.5 py-1 rounded-full text-[10px] font-medium tracking-wider uppercase transition-colors duration-200 cursor-pointer hover:bg-brand/10",
              isFetching ? "bg-brand/10 text-brand" : "bg-black/5 dark:bg-white/5 text-[var(--text-muted)]"
            )}
          >
            <RefreshCcw className={cn("h-3 w-3", isFetching && "animate-spin")} />
            {isFetching ? 'Polling' : 'Live'}
          </button>
        </div>

        <div className="flex items-center gap-3">
          <Select value={status} onValueChange={(v: string) => { setStatus(v); setPage(1); }}>
            <SelectTrigger className="w-[160px] bg-[var(--bg-card)]">
              <SelectValue placeholder="All Statuses" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Statuses</SelectItem>
              <SelectItem value="pending">Pending</SelectItem>
              <SelectItem value="processing">Processing</SelectItem>
              <SelectItem value="succeeded">Succeeded</SelectItem>
              <SelectItem value="failed">Failed</SelectItem>
              <SelectItem value="dead">Dead</SelectItem>
              <SelectItem value="cancelled">Cancelled</SelectItem>
            </SelectContent>
          </Select>
          {counts && (
            <p className="text-sm text-[var(--text-muted)]">
              {status === 'all'
                ? `${Object.values(counts).reduce((a, b) => a + b, 0)} total jobs`
                : `${counts[status as keyof typeof counts] || 0} ${status} jobs`}
            </p>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow className="bg-[var(--bg-subtle)] hover:bg-[var(--bg-subtle)] border-none">
              <TableHead className="w-[140px] font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">Status</TableHead>
              <TableHead className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">Job ID</TableHead>
              {!activeApiKey && (
                <TableHead className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">API Key</TableHead>
              )}
              <TableHead className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">Source URI</TableHead>
              <TableHead className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">Created</TableHead>
              <TableHead className="text-right font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell><Skeleton className="h-5 w-24" /></TableCell>
                  <TableCell><Skeleton className="h-4 w-32" /></TableCell>
                  {!activeApiKey && <TableCell><Skeleton className="h-4 w-20" /></TableCell>}
                  <TableCell><Skeleton className="h-4 w-48" /></TableCell>
                  <TableCell><Skeleton className="h-4 w-24" /></TableCell>
                  <TableCell className="text-right"><Skeleton className="h-4 w-16 ml-auto" /></TableCell>
                </TableRow>
              ))
            ) : isError ? (
              <TableRow>
                <TableCell colSpan={activeApiKey ? 5 : 6} className="h-48 text-center">
                  <div className="flex flex-col items-center gap-2">
                    <p className="text-sm font-medium text-destructive">Failed to load jobs</p>
                    <p className="text-xs text-[var(--text-muted)]">{(error as any)?.message || 'Check your connection and try again.'}</p>
                  </div>
                </TableCell>
              </TableRow>
            ) : !data?.jobs?.length ? (
              <TableRow>
                <TableCell colSpan={activeApiKey ? 5 : 6} className="h-48 text-center">
                  <div className="flex flex-col items-center gap-2">
                    <Inbox className="h-8 w-8 text-[var(--text-muted)] opacity-20 mb-2" />
                    <p className="text-sm font-medium text-[var(--text-secondary)]">No jobs found</p>
                    <p className="text-xs text-[var(--text-muted)]">Jobs initiated via API will appear here.</p>
                  </div>
                </TableCell>
              </TableRow>
            ) : (
              data.jobs.map((job) => (
                <TableRow key={job.id} className="group hover:bg-[var(--bg-subtle)]/50 transition-colors">
                  <TableCell>
                    <Badge variant={getStatusVariant(job.status)} className="capitalize text-[10px] px-2 py-0">
                      {job.status.replace('_', ' ')}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <code className="text-[11px] font-mono text-[var(--text-secondary)] bg-[var(--bg-subtle)] px-1.5 py-0.5 rounded border border-[var(--border-subtle)]">
                        {job.id.substring(0, 8)}
                      </code>
                      <button
                        onClick={(e) => {
                          e.preventDefault()
                          copyToClipboard(job.id)
                        }}
                        className="text-[var(--text-muted)] hover:text-brand transition-colors p-1"
                      >
                        {copiedId === job.id ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                      </button>
                    </div>
                  </TableCell>
                  {!activeApiKey && (
                    <TableCell>
                      <span className="text-[11px] font-medium text-[var(--text-muted)]">
                        {job.api_key_name || '—'}
                      </span>
                    </TableCell>
                  )}
                  <TableCell>
                    <div className="max-w-[280px] truncate text-sm text-[var(--text-secondary)] font-medium" title={job.source_uri}>
                      {job.source_uri}
                    </div>
                  </TableCell>
                  <TableCell className="text-sm text-[var(--text-secondary)]">
                    {formatRelativeTime(job.created_at)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Link
                      to={`/dashboard/jobs/${job.id}${searchParams.toString() ? `?${searchParams.toString()}` : ''}`}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand hover:underline transition-colors"
                    >
                      Inspect
                      <ArrowRight className="h-3 w-3" />
                    </Link>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {data && data.total > 20 && (
        <div className="flex items-center justify-between py-2">
          <p className="text-[11px] font-medium text-[var(--text-muted)] uppercase tracking-wider">
            Page {data.page} of {Math.ceil(data.total / 20)}
          </p>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              className="h-8 px-3 text-xs"
              disabled={page === 1}
              onClick={() => setPage(Math.max(1, page - 1))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="h-8 px-3 text-xs"
              disabled={page * 20 >= data.total}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
