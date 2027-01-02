import { Link } from 'react-router-dom'
import { PublicPage } from '@/components/common/PublicPage'
import { buttonVariants } from '@/components/ui/button'

/** The CLI does not exist yet. Do not show commands here until they are real. */
export function CliPage() {
  return (
    <PublicPage>
      <section className="mx-auto max-w-6xl space-y-5 px-4 py-16 sm:px-6 sm:py-24 lg:px-8">
        <h1 className="text-display max-w-3xl text-4xl sm:text-5xl">
          Flume for your terminal isn't ready yet
        </h1>
        <p className="max-w-prose text-lg text-[var(--text-secondary)]">
          We plan to make a command-line tool that does the same jobs as Flume Web, so you can trim,
          convert and download from a script. There is no release date. Until then, the API does all
          of it.
        </p>
        <div className="flex flex-col gap-3 pt-2 sm:flex-row">
          <a href="/docs" className={buttonVariants({ size: 'lg' })}>
            Read the API docs
          </a>
          <Link to="/web" className={buttonVariants({ variant: 'outline', size: 'lg' })}>
            Use Flume Web
          </Link>
        </div>
      </section>
    </PublicPage>
  )
}
