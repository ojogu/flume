import { useEffect, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { Menu, Sun, Moon } from 'lucide-react'
import { Button, buttonVariants } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Wordmark } from './Wordmark'
import { useTheme } from '@/hooks/useTheme'
import { useAuthStore } from '@/stores/authStore'
import { cn } from '@/lib/utils'

const navLinks = [
  { href: '/web', label: 'Web' },
  { href: '/cli', label: 'CLI' },
  { href: '/pricing', label: 'Pricing' },
  { href: '/dashboard', label: 'API' },
]

function NavItems({ className, onNavigate }: { className: string; onNavigate?: () => void }) {
  return (
    <>
      {navLinks.map((link) => (
        // NavLink sets aria-current="page" on the current item.
        <NavLink key={link.href} to={link.href} onClick={onNavigate} className={className}>
          {link.label}
        </NavLink>
      ))}
      {/* The docs are a separate app, so this is a full page load. */}
      <a href="/docs" className={className}>
        Docs
      </a>
    </>
  )
}

export function Navbar() {
  const { resolvedTheme, toggleTheme } = useTheme()
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const { accessToken, user, logout, hydrate } = useAuthStore()
  const isAuthenticated = !!accessToken
  const isWebContext = location.pathname.startsWith('/web')
  const signInHref = `/login?returnTo=${location.pathname}`

  useEffect(() => {
    hydrate()
  }, [hydrate])

  return (
    <header className="sticky top-0 z-50 w-full border-b border-[var(--border-subtle)] bg-[var(--bg)]">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">

        {/* Logo */}
        <Link to="/" className="flex items-center gap-2 shrink-0">
          <Wordmark variant={resolvedTheme} />
        </Link>

        {/* Desktop nav */}
        <nav aria-label="Main" className="hidden md:flex items-center gap-8">
          <NavItems className="inline-flex min-h-11 items-center text-base font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] aria-[current=page]:text-[var(--text-primary)] aria-[current=page]:underline aria-[current=page]:decoration-2 aria-[current=page]:underline-offset-8" />
        </nav>

        {/* Actions */}
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleTheme}
            aria-label={resolvedTheme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {resolvedTheme === 'dark' ? (
              <Sun className="h-4 w-4" />
            ) : (
              <Moon className="h-4 w-4" />
            )}
          </Button>

          {isAuthenticated ? (
            <div className="hidden md:flex items-center gap-6">
              {!isWebContext && (
                <Link
                  to="/dashboard"
                  className="text-base font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
                >
                  Dashboard
                </Link>
              )}
              <div className="flex items-center gap-3">
                {user?.picture ? (
                  <img
                    src={user.picture}
                    alt={user.name ?? ''}
                    width={32}
                    height={32}
                    className="h-8 w-8 rounded-full"
                  />
                ) : (
                  <div className="h-8 w-8 rounded-full bg-[var(--brand-light)] flex items-center justify-center">
                    <span className="text-xs font-semibold text-brand">
                      {user?.name?.charAt(0) ?? '?'}
                    </span>
                  </div>
                )}
                <button
                  onClick={logout}
                  className={cn(buttonVariants({ variant: 'ghost', size: 'sm' }), 'text-[var(--text-secondary)]')}
                >
                  Sign out
                </button>
              </div>
            </div>
          ) : (
            <Link
              to={signInHref}
              className={cn(
                buttonVariants({ variant: 'outline' }),
                'hidden md:inline-flex px-4 gap-2'
              )}
            >
              Sign in
            </Link>
          )}

          {/* Mobile menu */}
          <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
            <SheetTrigger
              render={
                <Button
                  variant="ghost"
                  size="icon"
                  className="md:hidden"
                  aria-label="Open navigation menu"
                />
              }
            >
              <Menu className="h-5 w-5" />
            </SheetTrigger>
            <SheetContent side="right" className="w-72">
              <SheetTitle className="sr-only">Menu</SheetTitle>
              <div className="flex flex-col gap-1 mt-8">
                <div className="mb-4 px-2">
                  <Wordmark variant={resolvedTheme} className="h-7" />
                </div>
                <NavItems
                  onNavigate={() => setMobileOpen(false)}
                  className="rounded-lg px-3 py-2.5 text-lg font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-subtle)] aria-[current=page]:bg-[var(--bg-subtle)]"
                />
                <div className="mt-4 px-1 flex flex-col gap-2">
                  {isAuthenticated ? (
                    <>
                      {!isWebContext && (
                        <Link
                          to="/dashboard"
                          onClick={() => setMobileOpen(false)}
                          className="rounded-lg px-3 py-2.5 text-base font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors"
                        >
                          Dashboard
                        </Link>
                      )}
                      <button
                        onClick={() => { logout(); setMobileOpen(false) }}
                        className={cn(buttonVariants({ variant: 'outline' }), 'w-full justify-center px-4 mt-2')}
                      >
                        Sign out
                      </button>
                    </>
                  ) : (
                    <Link
                      to={signInHref}
                      onClick={() => setMobileOpen(false)}
                      className={cn(buttonVariants({ variant: 'outline' }), 'w-full justify-center px-4 gap-2')}
                    >
                      Sign in
                    </Link>
                  )}
                </div>
              </div>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  )
}
