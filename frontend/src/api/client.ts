export const API_BASE = import.meta.env.VITE_API_BASE_URL || ''

const TOKEN_STORAGE_KEY = 'toi_access_token'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY)
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
  }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken()
  const headers = new Headers(options.headers || {})

  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const maxAttempts = 3
  let res!: Response
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      res = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers,
      })
    } catch {
      if (attempt < maxAttempts) {
        await new Promise((r) => setTimeout(r, attempt * 3000))
        continue
      }
      throw new ApiError(
        0,
        `Cannot reach the TOI backend at ${API_BASE || window.location.origin}. Check that the API server is running and CORS allows this site.`
      )
    }
    if ((res.status === 502 || res.status === 503 || res.status === 504) && attempt < maxAttempts) {
      await new Promise((r) => setTimeout(r, attempt * 3000))
      continue
    }
    break
  }

  if (!res.ok) {
    let message = `Request failed with HTTP ${res.status}`
    let gotApiJson = false
    try {
      const data = await res.json()
      gotApiJson = true
      if (typeof data?.detail === 'string') {
        message = data.detail
      } else if (Array.isArray(data?.detail)) {
        message = data.detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join('; ')
      }
    } catch {
      // ignore json parse failure
    }
    if (!gotApiJson && (res.status === 502 || res.status === 503 || res.status === 504)) {
      message =
        `The TOI backend server is waking up or timed out (HTTP ${res.status}). ` +
        'Please wait a few seconds and try again.'
    }
    // A non-JSON 404/405 on an /api path means no FastAPI backend answered (e.g. static-only hosting).
    if (!gotApiJson && (res.status === 404 || res.status === 405) && path.startsWith('/api/')) {
      message =
        `TOI backend API not found at ${API_BASE || window.location.origin}/api. ` +
        'This site is serving only the frontend. Deploy the FastAPI backend and set TOI_BACKEND_URL ' +
        '(Netlify proxy) or VITE_API_BASE_URL, then redeploy.'
    }
    if (res.status === 401 && path !== '/api/auth/login') {
      setStoredToken(null)
    }
    throw new ApiError(res.status, message)
  }

  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return (await res.json()) as T
  }
  return (await res.text()) as unknown as T
}

export async function downloadFile(path: string, fallbackFilename: string): Promise<void> {
  const token = getStoredToken()
  const headers = new Headers()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(`${API_BASE}${path}`, { headers })
  if (!res.ok) {
    let message = `Download failed (HTTP ${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) message = err.detail
    } catch {
      // ignore
    }
    throw new ApiError(res.status, message)
  }
  const blob = await res.blob()
  const disp = res.headers.get('content-disposition') || ''
  const match = disp.match(/filename="?([^";]+)"?/i)
  const filename = match ? match[1] : fallbackFilename
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export const api = {
  get: <T>(path: string) => request<T>(path, { method: 'GET' }),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: 'POST',
      body: body instanceof FormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: 'PATCH', body: JSON.stringify(body) }),
  del: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
}
