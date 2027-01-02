import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Wordmark } from '@/components/common/Wordmark'

interface StatusPageProps {
  title: ReactNode
  text: string
  children: ReactNode
}

/** Full-page message with a way back: 404, crash, failed sign-in. */
export function StatusPage({ title, text, children }: StatusPageProps) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-3xl flex-col justify-center px-4 py-16 sm:px-6">
      <Link to="/" className="mb-12 inline-flex min-h-11 items-center self-start">
        <Wordmark />
      </Link>
      <h1 className="text-display text-4xl sm:text-6xl">{title}</h1>
      <p className="mt-4 max-w-prose text-lg text-[var(--text-secondary)]">{text}</p>
      <div className="mt-8 flex flex-col gap-3 sm:flex-row">{children}</div>
    </main>
  )
}
