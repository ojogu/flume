import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { LoaderCircle } from 'lucide-react'
import { useAuthStore } from '@/stores/authStore'
import { buttonVariants } from '@/components/ui/button'
import { StatusPage } from '@/components/common/StatusPage'
import { API_BASE } from '@/lib/config'
import { consumeReturnTo } from '@/lib/returnTo'

export function CallbackPage() {
  const navigate = useNavigate()
  const { setTokens, setUser } = useAuthStore()
  const [status, setStatus] = useState<'loading' | 'error'>('loading')

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const accessToken = params.get('access-token')
    const refreshToken = params.get('refresh-token')
    const error = params.get('error')
    const onboarded = params.get('onboarded')

    if (error || !accessToken || !refreshToken) {
      setStatus('error')
      return
    }

    setTokens(accessToken, refreshToken)

    fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
      .then((res) => res.json())
      .then((body) => {
        if (body.status === 'success' && body.data) {
          setUser(body.data)
        } else {
          setUser({
            id: '',
            email: JSON.parse(atob(accessToken.split('.')[1])).user.email,
            name: null,
            picture: null,
            onboarded: onboarded === 'true',
            is_admin: false,
          })
        }
      })
      .catch(() => {
        setUser({
          id: '',
          email: JSON.parse(atob(accessToken.split('.')[1])).user.email,
          name: null,
          picture: null,
          onboarded: onboarded === 'true',
          is_admin: false,
        })
      })
      .finally(() => {
        window.history.replaceState({}, '', '/callback')
        navigate(consumeReturnTo(), { replace: true })
      })
  }, [navigate, setTokens, setUser])

  if (status === 'error') {
    return (
      <StatusPage
        title="You're not signed in yet"
        text="The sign-in link may have expired or been used already. Ask for a new one."
      >
        <a href="/login" className={buttonVariants({ size: 'lg' })}>
          Sign in again
        </a>
      </StatusPage>
    )
  }

  return (
    <main className="grid min-h-dvh place-items-center px-4">
      <div className="flex items-center gap-3" role="status">
        <LoaderCircle className="h-6 w-6 animate-spin text-brand" aria-hidden="true" />
        <h1 className="text-lg">Signing you in…</h1>
      </div>
    </main>
  )
}
