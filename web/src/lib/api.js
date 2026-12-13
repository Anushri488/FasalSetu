// Small fetch wrapper: JWT auth with silent refresh, and an offline-friendly
// cache for GET requests (serves the last good response when the network
// fails, which matters on patchy rural connections).

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/$/, '')

const TOKENS_KEY = 'fs_tokens'
const CACHE_PREFIX = 'fs_cache:'
const CACHE_MAX_AGE = 1000 * 60 * 60 * 24 * 3 // 3 days

export const tokens = {
  get: () => JSON.parse(localStorage.getItem(TOKENS_KEY) || 'null'),
  set: (t) => localStorage.setItem(TOKENS_KEY, JSON.stringify(t)),
  clear: () => localStorage.removeItem(TOKENS_KEY),
}

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message)
    this.status = status
    this.data = data
  }
}

function errorMessage(data, status) {
  if (!data) return `Request failed (${status})`
  if (typeof data === 'string') return data
  if (data.detail) return data.detail
  const first = Object.entries(data)[0]
  if (first) {
    const [k, v] = first
    const msg = Array.isArray(v) ? v[0] : typeof v === 'object' ? JSON.stringify(v) : v
    return k === 'non_field_errors' ? msg : `${k}: ${msg}`
  }
  return `Request failed (${status})`
}

let refreshing = null
async function refreshAccess() {
  const t = tokens.get()
  if (!t?.refresh) return false
  refreshing ??= fetch(`${API_URL}/auth/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: t.refresh }),
  })
    .then(async (r) => {
      if (!r.ok) throw new Error('refresh failed')
      const d = await r.json()
      tokens.set({ ...t, access: d.access })
      return true
    })
    .catch(() => {
      tokens.clear()
      window.dispatchEvent(new Event('fs:logout'))
      return false
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

function qs(params) {
  if (!params) return ''
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') p.set(k, v)
  })
  const s = p.toString()
  return s ? `?${s}` : ''
}

export async function api(path, { method = 'GET', params, body, auth = true, retry = true } = {}) {
  const url = `${API_URL}${path}${qs(params)}`
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const t = tokens.get()
  if (auth && t?.access) headers.Authorization = `Bearer ${t.access}`

  let res
  try {
    res = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  } catch {
    if (method === 'GET') {
      const cached = readCache(url)
      if (cached) return Array.isArray(cached.data) ? cached.data : { ...cached.data, _offline: true, _cachedAt: cached.at }
    }
    throw new ApiError('Network error – check your internet connection.', 0)
  }

  if (res.status === 401 && auth && t?.refresh && retry) {
    if (await refreshAccess()) return api(path, { method, params, body, auth, retry: false })
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status, data)
  if (method === 'GET' && data && typeof data === 'object') writeCache(url, data)
  return data
}

function readCache(url) {
  try {
    const v = JSON.parse(localStorage.getItem(CACHE_PREFIX + url) || 'null')
    if (v && Date.now() - v.at < CACHE_MAX_AGE) return v
  } catch {
    /* ignore */
  }
  return null
}

function writeCache(url, data) {
  try {
    localStorage.setItem(CACHE_PREFIX + url, JSON.stringify({ at: Date.now(), data }))
  } catch {
    // Storage full: drop old cache entries.
    Object.keys(localStorage)
      .filter((k) => k.startsWith(CACHE_PREFIX))
      .forEach((k) => localStorage.removeItem(k))
  }
}
