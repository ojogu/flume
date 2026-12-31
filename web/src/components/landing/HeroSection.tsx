import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

export function HeroSection() {
  const navigate = useNavigate()
  const [link, setLink] = useState('')

  const start = (e: React.FormEvent) => {
    e.preventDefault()
    // Passed as router state, not in the URL, so people's links stay out of server logs.
    navigate('/web', { state: { link: link.trim() } })
  }

  return (
    <section className="py-14 sm:py-24">
      <div className="mx-auto grid max-w-6xl items-end gap-10 px-4 sm:px-6 lg:grid-cols-[1.25fr_1fr] lg:gap-16 lg:px-8">
        <div>
          <h1 className="text-display text-4xl sm:text-5xl lg:text-6xl">
            Trim, <span className="word-narrow">shrink</span> or{' '}
            <span className="word-wide">resize</span> a video from its link
          </h1>
          <p className="mt-5 max-w-prose text-lg text-[var(--text-secondary)]">
            Flume gets the video, makes the change and gives you the file. There is nothing to
            install, and you don't need an account to try it.
          </p>
        </div>

        <form onSubmit={start} className="space-y-3">
          <Label htmlFor="hero-link" className="text-base">Video link</Label>
          <Input
            id="hero-link"
            type="url"
            inputMode="url"
            autoComplete="off"
            required
            placeholder="https://youtube.com/watch?v=…"
            value={link}
            onChange={(e) => setLink(e.target.value)}
            aria-describedby="hero-link-help"
            className="h-14 text-lg"
          />
          <Button type="submit" size="lg" className="h-14 w-full text-lg">
            Choose what to do with it
          </Button>
          <p id="hero-link-help" className="text-sm text-[var(--text-muted)]">
            Works with public videos from YouTube, TikTok, X and other sites. You can upload a file
            on the next page.
          </p>
        </form>
      </div>
    </section>
  )
}
