
import { createContext } from 'react'
import type { UserIdentity } from '../types/api'

export type SignUpResult = {
  requiresEmailConfirmation: boolean
}

export type AuthContextValue = {
  user: UserIdentity | null
  isLoading: boolean
  isConfigured: boolean
  authError: string | null
  signIn: (email: string, password: string) => Promise<void>
  signUp: (
    email: string,
    password: string,
  ) => Promise<SignUpResult>
  signOut: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined)
