import { PublicPage } from '@/components/common/PublicPage'
import { DeveloperSection } from '@/components/landing/DeveloperSection'
import { ExampleSection } from '@/components/landing/ExampleSection'
import { HeroSection } from '@/components/landing/HeroSection'
import { JobsToDoSection } from '@/components/landing/JobsToDoSection'

export function LandingPage() {
  return (
    <PublicPage>
      <HeroSection />
      <JobsToDoSection />
      <ExampleSection />
      <DeveloperSection />
    </PublicPage>
  )
}
