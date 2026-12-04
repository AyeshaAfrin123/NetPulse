export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export class ApiClient {
  private readonly token: string | null
  private readonly onUnauthorized: () => void

  constructor(token: string | null = null, onUnauthorized: () => void = () => {}) {
    this.token = token
    this.onUnauthorized = onUnauthorized
  }

  async request(path: string, options: RequestInit = {}): Promise<Response> {
    if (!/^\/(?:auth\/(?:login|me)|devices(?:\/[^/?#]+(?:\/status)?)?|analytics\/devices)(?:\?[^#]*)?$/.test(path)) {
      throw new Error('Invalid API path.')
    }
    const headers = new Headers(options.headers)
    if (this.token) headers.set('Authorization', `Bearer ${this.token}`)
    let response: Response
    try {
      response = await fetch(path, {
        ...options,
        headers,
        credentials: 'omit',
        redirect: 'error',
      })
    } catch (error: unknown) {
      if (error instanceof DOMException && error.name === 'AbortError') throw error
      throw new ApiError(0, 'Unable to reach the server. Check your connection and try again.')
    }
    if (response.status === 401) {
      if (this.token) this.onUnauthorized()
      throw new ApiError(401, 'Your session is invalid or has expired. Please sign in again.')
    }
    if (response.status === 403) throw new ApiError(403, 'You do not have permission to perform this action.')
    if (response.status === 422) throw new ApiError(422, 'Please check the submitted information and try again.')
    if (response.status === 409) throw new ApiError(409, 'A device with this ID already exists.')
    if (!response.ok) throw new ApiError(response.status, `Request failed (HTTP ${response.status}).`)
    return response
  }
}
