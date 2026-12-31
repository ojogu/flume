import type { ReactNode } from 'react'
import { Navbar } from '@/components/common/Navbar'
import { Footer } from '@/components/common/Footer'

/** Page frame for everything under /web. */
export function WebLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <Navbar />
      {/* Full height, so the footer does not jump while content loads. */}
      <main className="min-h-[calc(100dvh-4rem)] mx-auto w-full max-w-3xl flex-1 px-4 py-10 sm:px-6 sm:py-14 lg:px-8">
        {children}
      </main>
      <Footer />
    </div>
  )
}
