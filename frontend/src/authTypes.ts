export interface UserProfile {
  id: number
  username: string
  role: 'admin' | 'viewer'
  is_active: boolean
  created_at: string
}

export function isUserProfile(value: unknown): value is UserProfile {
  if (typeof value !== 'object' || value === null) return false
  return 'id' in value && typeof value.id === 'number' &&
    'username' in value && typeof value.username === 'string' &&
    'role' in value && (value.role === 'admin' || value.role === 'viewer') &&
    'is_active' in value && value.is_active === true &&
    'created_at' in value && typeof value.created_at === 'string'
}
