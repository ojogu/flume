import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LoaderCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Wordmark } from '@/components/common/Wordmark'
import { useAuthStore } from '@/stores/authStore'
import { adminLogin } from '@/lib/admin'

export function AdminLoginPage() {
  const navigate = useNavigate()
  const { setTokens, setUser } = useAuthStore()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    try {
      const data = await adminLogin(email, password)
      setTokens(data.access_token, data.refresh_token)
      setUser(data.user)
      navigate('/admin/platforms', { replace: true })
    } catch (err: any) {
      setError(err.message || 'Invalid credentials')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center px-4 py-16">
      <div className="w-full max-w-sm">
        <div>
          <div>
            <div className="mb-8">
              <Link to="/" className="mb-10 inline-flex min-h-11 items-center">
                <Wordmark />
              </Link>
              <h1 className="text-display text-3xl">Admin sign-in</h1>
              <p className="mt-2 text-[var(--text-secondary)]">For people who run Flume.</p>
            </div>

            <form onSubmit={handleSubmit}>
              <Label htmlFor="email" className="mb-2">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <Label htmlFor="password" className="mb-2 mt-4">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="mb-4"
              />
              <Button type="submit" variant="default" className="w-full mt-3" disabled={loading}>
                {loading && <LoaderCircle className="h-4 w-4 animate-spin" />}
                {loading ? 'Signing in…' : 'Sign in'}
              </Button>
            </form>

            {error && (
              <p className="mt-4 text-destructive" role="alert">
                {error}
              </p>
            )}
          </div>
          <p className="mt-6 text-sm text-[var(--text-secondary)]">
            <a href="/login" className="underline hover:text-[var(--text-secondary)]">Not an admin? Sign in here</a>
          </p>
        </div>
      </div>
    </main>
  )
}
