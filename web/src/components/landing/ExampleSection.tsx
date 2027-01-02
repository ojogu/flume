import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button'
import { formatTimecode } from '@/lib/presets'
import { formatMediaLength } from '@/lib/utils'

// One example job. The bars are drawn to scale from these numbers.
const LENGTH = 372
const START = 130
const END = 245

const pct = (seconds: number) => `${(seconds / LENGTH) * 100}%`

export function ExampleSection() {
  return (
    <section className="py-16 sm:py-24">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <h2 className="text-display max-w-2xl text-3xl sm:text-4xl">
          Say you only want the middle two minutes
        </h2>

        <div className="mt-10 space-y-3">
          <p className="text-lg">
            You paste a video that is{' '}
            <strong className="font-semibold">{formatMediaLength(LENGTH)}</strong> long.
          </p>
          <div
            className="relative h-16 overflow-hidden rounded-lg bg-[var(--bg-subtle)]"
            role="img"
            aria-label={`A bar for the whole video, with ${formatTimecode(START)} to ${formatTimecode(END)} marked`}
          >
            <div
              className="absolute inset-y-0 bg-brand"
              style={{ left: pct(START), width: pct(END - START) }}
            />
          </div>
          <div className="relative h-6 text-sm tabular-nums text-[var(--text-secondary)]" aria-hidden="true">
            <span className="absolute left-0">0:00</span>
            <span className="absolute -translate-x-1/2" style={{ left: pct(START) }}>
              {formatTimecode(START)}
            </span>
            <span className="absolute -translate-x-1/2" style={{ left: pct(END) }}>
              {formatTimecode(END)}
            </span>
            <span className="absolute right-0">{formatTimecode(LENGTH)}</span>
          </div>
        </div>

        <div className="mt-8 space-y-3">
          <p className="text-lg">
            You choose Trim, type {formatTimecode(START)} and {formatTimecode(END)}, and download a
            video that is{' '}
            <strong className="font-semibold">{formatMediaLength(END - START)}</strong> long.
          </p>
          <div
            className="h-16 rounded-lg bg-brand"
            style={{ width: pct(END - START) }}
            aria-hidden="true"
          />
        </div>

        <Link to="/web?do=trim" className={`${buttonVariants({ variant: 'outline', size: 'lg' })} mt-10`}>
          Trim a video
        </Link>
      </div>
    </section>
  )
}
