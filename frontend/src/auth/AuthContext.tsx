
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import type { Session } from '@supabase/supabase-js'
import { API_BASE_URL } from '../services/api'
import { isSupabaseConfigured, supabase } from '../services/supabase'
import type { UserIdentity } from '../types/api'
import { AuthContext, type AuthContextValue } from './AuthContextStore'

async function verifyBackendSession(session: Session): Promise<UserIdentity> {
  const response = await fetch(`${API_BASE_URL}/auth/me`, {
    headers: {
      Authorization: `Bearer ${session.access_token}`,
      Accept: 'application/json',
    },
    credentials: 'omit',
  })

  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail || `Backend authentication failed (${response.status}).`)
  }

  return response.json() as Promise<UserIdentity>
}

async function bootstrapWorkspace(session: Session): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/workspaces/bootstrap`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${session.access_token}`,
      Accept: 'application/json',
    },
    credentials: 'omit',
  })

  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail || `Workspace setup failed (${response.status}).`)
  }
}

async function establishApplicationSession(session: Session): Promise<UserIdentity> {
  const identity = await verifyBackendSession(session)
  await bootstrapWorkspace(session)
  return identity
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserIdentity | null>(null)
  const [isLoading, setIsLoading] = useState(isSupabaseConfigured)
  const [authError, setAuthError] = useState<string | null>(null)

  useEffect(() => {
    const client = supabase
    if (!client) return

    let active = true

    const applySession = async (session: Session | null) => {
      if (!session) {
        if (active) {
          setUser(null)
          setAuthError(null)
          setIsLoading(false)
        }
        return
      }

      try {
        const identity = await establishApplicationSession(session)

        if (active) {
          setUser(identity)
          setAuthError(null)
        }
      } catch (error) {
        if (active) {
          setUser(null)
          setAuthError(
            error instanceof Error
              ? error.message
              : 'Unable to validate your session.',
          )
        }
      } finally {
        if (active) setIsLoading(false)
      }
    }

    void client.auth.getSession().then(({ data, error }) => {
      if (error) {
        if (active) {
          setAuthError(error.message)
          setIsLoading(false)
        }
        return
      }

      void applySession(data.session)
    })

    const { data: authListener } = client.auth.onAuthStateChange(
      (_event, session) => {
        Promise.resolve().then(() => applySession(session))
      },
    )

    return () => {
      active = false
      authListener.subscription.unsubscribe()
    }
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    if (!supabase) {
      throw new Error('Supabase is not configured. Check frontend/.env.local.')
    }

    setAuthError(null)

    const { data, error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    })

    if (error) throw new Error(error.message)

    if (!data.session) {
      throw new Error('Supabase did not return an active session.')
    }

    try {
      const identity = await establishApplicationSession(data.session)
      setUser(identity)
    } catch (error) {
      await supabase.auth.signOut()
      throw error
    }
  }, [])

  const signUp = useCallback(async (
    email: string,
    password: string,
  ) => {
    if (!supabase) {
      throw new Error('Supabase is not configured. Check frontend/.env.local.')
    }

    setAuthError(null)

    const { data, error } = await supabase.auth.signUp({
      email: email.trim(),
      password,
      options: {
        emailRedirectTo: window.location.origin,
      },
    })

    if (error) throw new Error(error.message)

    if (!data.session) {
      setUser(null)

      return {
        requiresEmailConfirmation: true,
      }
    }

    try {
      const identity = await establishApplicationSession(data.session)
      setUser(identity)

      return {
        requiresEmailConfirmation: false,
      }
    } catch (error) {
      await supabase.auth.signOut()
      throw error
    }
  }, [])

  const signOut = useCallback(async () => {
    if (!supabase) return

    const { error } = await supabase.auth.signOut()

    if (error) throw new Error(error.message)

    setUser(null)
    setAuthError(null)
  }, [])

  const value = useMemo<AuthContextValue>(() => ({
    user,
    isLoading,
    isConfigured: isSupabaseConfigured,
    authError,
    signIn,
    signUp,
    signOut,
  }), [user, isLoading, authError, signIn, signUp, signOut])

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}
