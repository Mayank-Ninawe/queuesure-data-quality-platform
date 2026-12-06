
import { useState, type FormEvent } from 'react'
import { ArrowRight, Database, ShieldCheck, UserPlus } from 'lucide-react'
import { useAuth } from '../auth/useAuth'
import './LoginPage.css'

type AuthMode = 'signin' | 'signup'

export function LoginPage() {
  const { signIn, signUp, isConfigured, authError } = useAuth()

  const [mode, setMode] = useState<AuthMode>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [confirmationMessage, setConfirmationMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  function changeMode(nextMode: AuthMode) {
    setMode(nextMode)
    setError(null)
    setConfirmationMessage(null)
    setPassword('')
    setConfirmPassword('')
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setConfirmationMessage(null)

    if (mode === 'signup') {
      if (password.length < 8) {
        setError('Password must contain at least 8 characters.')
        return
      }

      if (password !== confirmPassword) {
        setError('Passwords do not match.')
        return
      }
    }

    setIsSubmitting(true)

    try {
      if (mode === 'signup') {
        const result = await signUp(email, password)

        if (result.requiresEmailConfirmation) {
          setConfirmationMessage(
            'Your account has been created. Check your email and click the confirmation link. After verification, return here and sign in.',
          )
          setPassword('')
          setConfirmPassword('')
        }
      } else {
        await signIn(email, password)
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Authentication failed. Please try again.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  const isSignUp = mode === 'signup'

  return (
    <main className="login-screen">
      <section className="login-card">
        <div className="login-brand">
          <span className="login-brand__mark">Q</span>
          <span>
            <strong>QueueSure</strong>
            <small>DATA QUALITY PLATFORM</small>
          </span>
        </div>

        <div className="auth-mode-switch" aria-label="Authentication mode">
          <button
            type="button"
            className={!isSignUp ? 'auth-mode-switch__active' : ''}
            onClick={() => changeMode('signin')}
            aria-pressed={!isSignUp}
          >
            Sign In
          </button>
          <button
            type="button"
            className={isSignUp ? 'auth-mode-switch__active' : ''}
            onClick={() => changeMode('signup')}
            aria-pressed={isSignUp}
          >
            Create Account
          </button>
        </div>

        <div className="login-heading">
          <span className="login-heading__icon">
            {isSignUp ? <UserPlus size={20} /> : <Database size={20} />}
          </span>

          <p className="login-eyebrow">
            {isSignUp ? 'START YOUR WORKSPACE' : 'SECURE WORKSPACE ACCESS'}
          </p>

          <h1>{isSignUp ? 'Create your account' : 'Welcome back'}</h1>

          <p>
            {isSignUp
              ? 'Create your free account and start building your own annotation workspace.'
              : 'Sign in with your QueueSure account to access your workspace.'}
          </p>
        </div>

        {!isConfigured && (
          <div className="login-alert" role="alert">
            Frontend Supabase settings are missing. Check frontend/.env.local
            and restart Vite.
          </div>
        )}

        {(error || authError) && (
          <div className="login-alert" role="alert">
            {error || authError}
          </div>
        )}

        {confirmationMessage && (
          <div className="login-success" role="status">
            <strong>Check your email</strong>
            <p>{confirmationMessage}</p>
          </div>
        )}

        <form className="login-form" onSubmit={handleSubmit}>
          <label htmlFor="login-email">Email address</label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@company.com"
            required
          />

          <label htmlFor="login-password">Password</label>
          <input
            id="login-password"
            type="password"
            autoComplete={isSignUp ? 'new-password' : 'current-password'}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder={isSignUp ? 'At least 8 characters' : 'Enter your password'}
            minLength={isSignUp ? 8 : undefined}
            required
          />

          {isSignUp && (
            <>
              <label htmlFor="confirm-password">Confirm password</label>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                placeholder="Re-enter your password"
                minLength={8}
                required
              />
            </>
          )}

          <button type="submit" disabled={!isConfigured || isSubmitting}>
            {isSubmitting
              ? (isSignUp ? 'Creating account...' : 'Signing in...')
              : (isSignUp ? 'Create Account' : 'Sign in to QueueSure')}

            {!isSubmitting && <ArrowRight size={16} />}
          </button>
        </form>

        <div className="auth-mode-footer">
          {isSignUp ? 'Already have an account?' : "Don't have an account?"}
          <button
            type="button"
            onClick={() => changeMode(isSignUp ? 'signin' : 'signup')}
          >
            {isSignUp ? 'Sign in' : 'Create an account'}
          </button>
        </div>

        <div className="login-security">
          <ShieldCheck size={15} />
          Authentication is verified by Supabase and the QueueSure API.
        </div>
      </section>

      <p className="login-footer">
        QueueSure · Customer Support Annotation &amp; Dataset Quality
      </p>
    </main>
  )
}
