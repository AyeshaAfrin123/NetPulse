import { useCallback, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiClient, ApiError } from './api'
import { AuthContext } from './authContext'
import type { Session } from './authContext'
import { isUserProfile } from './authTypes'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const generation = useRef(0)
  const loginRequest = useRef<AbortController | null>(null)

  const logout = useCallback(() => {
    generation.current += 1
    loginRequest.current?.abort()
    loginRequest.current = null
    setSession(null)
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    loginRequest.current?.abort()
    const controller = new AbortController()
    loginRequest.current = controller
    const currentGeneration = ++generation.current
    try {
      const response = await new ApiClient().request('/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
        signal: controller.signal,
      })
      const result: unknown = await response.json()
      if (typeof result !== 'object' || result === null || !('access_token' in result) ||
          typeof result.access_token !== 'string' || !result.access_token ||
          !('token_type' in result) || result.token_type !== 'bearer') {
        throw new Error('The server returned an invalid login response.')
      }
      const api = new ApiClient(result.access_token, () => {
        if (generation.current === currentGeneration) logout()
      })
      const profileResponse = await api.request('/auth/me', { signal: controller.signal })
      const user: unknown = await profileResponse.json()
      if (!isUserProfile(user)) throw new Error('The server returned an invalid profile.')
      if (generation.current === currentGeneration && !controller.signal.aborted) {
        setSession({ user, api })
      }
    } catch (error: unknown) {
      if (error instanceof ApiError && (error.status === 401 || error.status === 422)) {
        throw new Error('Unable to sign in. Check your credentials and try again.')
      }
      throw error
    } finally {
      if (loginRequest.current === controller) loginRequest.current = null
    }
  }, [logout])

  return <AuthContext.Provider value={{ session, login, logout }}>{children}</AuthContext.Provider>
}
