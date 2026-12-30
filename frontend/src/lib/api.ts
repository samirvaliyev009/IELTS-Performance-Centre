export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) { super(message) }
  get notConfigured() { return this.code === 'not_configured' }
}

const OFFLINE = 'The application is not answering. Check that it is running (start.bat). Unsaved text stays in this window.'

async function request<T>(method: string, path: string, body?: unknown, options: { keepalive?: boolean; signal?: AbortSignal; raw?: BodyInit } = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      credentials: 'same-origin',
      headers: body !== undefined ? { 'content-type': 'application/json' } : undefined,
      body: options.raw ?? (body !== undefined ? JSON.stringify(body) : undefined),
      keepalive: options.keepalive,
      signal: options.signal,
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(OFFLINE, 0)
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('session-ended'))
    throw new ApiError(typeof data?.detail === 'string' ? data.detail : `The request failed (${response.status}).`, response.status, data?.code)
  }
  return data as T
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>('GET', path, undefined, { signal }),
  post: <T>(path: string, body: unknown = {}) => request<T>('POST', path, body),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown, keepalive = false) => request<T>('PATCH', path, body, { keepalive }),
  delete: <T>(path: string) => request<T>('DELETE', path),
  upload: <T>(method: 'POST' | 'PUT', path: string, raw: BodyInit) => request<T>(method, path, undefined, { raw }),
}

export const query = (values: Record<string, string | number | boolean | null | undefined>) => {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  const text = search.toString()
  return text ? `?${text}` : ''
}
export const message = (error: unknown) => (error instanceof Error ? error.message : 'Something went wrong.')
