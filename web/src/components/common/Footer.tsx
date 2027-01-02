import { Link } from 'react-router-dom'
import { Wordmark } from './Wordmark'

const LINK =
  'inline-flex min-h-11 items-center text-base text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)]'

export function Footer() {
  return (
    <footer className="bg-[var(--bg-subtle)]">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
        <div>
          <Link to="/" className="inline-flex min-h-11 items-center">
            <Wordmark />
          </Link>
          <p className="text-sm text-[var(--text-muted)]">© 2026 Flume</p>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-8">
          <Link to="/web" className={LINK}>Flume Web</Link>
          <Link to="/dashboard" className={LINK}>API dashboard</Link>
          <Link to="/cli" className={LINK}>CLI</Link>
          <Link to="/pricing" className={LINK}>Pricing</Link>
          <a href="/docs" className={LINK}>Docs</a>
          <a href="https://github.com/ojogu/flume" className={LINK}>GitHub</a>
          <a href="mailto:support@ojogulabs.xyz" className={LINK}>Email us</a>
        </nav>
      </div>
    </footer>
  )
}
