import { useState } from 'react'
import type { FormEvent } from 'react'
import { useAuth } from './authContext'

export default function LoginPage() {
  const { login } = useAuth()
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const username = String(values.get('username') ?? '')
    const password = String(values.get('password') ?? '')
    const passwordInput = form.elements.namedItem('password')
    if (passwordInput instanceof HTMLInputElement) passwordInput.value = ''
    setError('')
    setLoading(true)
    try {
      await login(username, password)
    } catch (reason: unknown) {
      if (!(reason instanceof DOMException && reason.name === 'AbortError')) {
        setError(reason instanceof Error ? reason.message : 'Unable to sign in. Please try again.')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-heading">
        <div className="login-brand"><span className="brand-mark" aria-hidden="true">N</span> NetPulse</div>
        <p className="login-eyebrow">NETWORK MONITORING</p>
        <h1 id="login-heading">Welcome back</h1>
        <p className="login-description">Sign in to access your network dashboard.</p>
        <form onSubmit={handleSubmit} aria-busy={loading}>
          {error && <p className="form-error" role="alert">{error}</p>}
          <label htmlFor="username">Username</label>
          <input id="username" name="username" autoComplete="username" required maxLength={128} disabled={loading} />
          <label htmlFor="password">Password</label>
          <div className="password-field">
            <input id="password" name="password" type={showPassword ? 'text' : 'password'}
              autoComplete="current-password" required maxLength={1024} disabled={loading} />
            <button type="button" className="password-toggle" aria-pressed={showPassword}
              onClick={() => setShowPassword((value) => !value)}>
              {showPassword ? 'Hide' : 'Show'} password
            </button>
          </div>
          <button type="submit" className="primary-button login-submit" disabled={loading}>
            {loading ? 'Signing in...' : 'Sign in'}
          </button>
          {loading && <p className="form-progress" role="status">Signing in...</p>}
        </form>
        <p className="login-note">Access is limited to authorized users.</p>
      </section>
    </main>
  )
}
