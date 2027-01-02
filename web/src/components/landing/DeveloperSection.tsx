import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button'

const REQUEST = `curl -X POST https://api.flume.ojogulabs.xyz/v1/job \\
  -H "X-API-Key: $FLUME_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "source": {
      "type": "video",
      "uri": "https://storage.example.com/demo.mp4"
    },
    "pipeline": [
      { "operation": "trim",
        "params": { "start": "0:00", "end": "0:10" } }
    ]
  }'`

export function DeveloperSection() {
  return (
    <section className="bg-[var(--bg-subtle)] py-16 sm:py-24">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 sm:px-6 lg:grid-cols-[1fr_1.25fr] lg:gap-16 lg:px-8">
        <div className="space-y-5">
          <h2 className="text-display text-3xl sm:text-4xl">Doing this from your own app?</h2>
          <p className="text-lg text-[var(--text-secondary)]">
            The same jobs run over an API. Send a request, and Flume calls your webhook when the
            file is ready.
          </p>
          <div className="flex flex-wrap gap-3">
            <a href="/docs" className={buttonVariants({ variant: 'outline', size: 'lg' })}>
              Read the docs
            </a>
            <Link to="/dashboard" className={buttonVariants({ variant: 'ghost', size: 'lg' })}>
              Get an API key
            </Link>
          </div>
          <p className="text-[var(--text-secondary)]">
            A command-line tool is planned too.{' '}
            <Link to="/cli" className="font-semibold text-brand underline underline-offset-4">
              About the CLI
            </Link>
          </p>
        </div>

        <pre
          className="min-w-0 overflow-x-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 text-sm leading-relaxed"
          tabIndex={0}
          aria-label="Example API request that trims a video"
        >
          <code>{REQUEST}</code>
        </pre>
      </div>
    </section>
  )
}
