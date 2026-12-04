import { createContext, useContext } from 'react'
import type { ApiClient } from './api'
import type { UserProfile } from './authTypes'

export interface Session {
  user: UserProfile
  api: ApiClient
}

interface AuthContextValue {
  session: Session | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is missing.')
  return context
}
