import { normalizeApiError } from '../utils/errors.js'
import { trustedApiUrl } from './trustedApiPath.js'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api').replace(/\/$/, '')
const DEFAULT_TIMEOUT_MS = Number(import.meta.env.VITE_API_TIMEOUT_MS || 20000)

const ACCESS_KEY = 'edusphere_access'
const REFRESH_KEY = 'edusphere_refresh'
let refreshPromise = null
let refreshEpoch = -1
let authEpoch = 0 // changes on login/logout/account switch, not access-token refresh
// Only concurrent, identical GETs are combined. Never cache across requests,
// and never coalesce mutations or abortable reads.
const pendingGets = new Map()

export function getAccessToken() {
  return sessionStorage.getItem(ACCESS_KEY)
}

// Stable login/logout generation; unlike the token string, rotation does not change it.
export function getAuthEpoch() { return authEpoch }

export function getRefreshToken() {
  return sessionStorage.getItem(REFRESH_KEY)
}

export function setTokens({ access, refresh }) {
  if ((access && access !== getAccessToken()) || (refresh && refresh !== getRefreshToken())) {
    authEpoch += 1
    pendingGets.clear()
  }
  if (access) sessionStorage.setItem(ACCESS_KEY, access)
  if (refresh) sessionStorage.setItem(REFRESH_KEY, refresh)
}

// Refresh rotation changes token strings inside ONE authenticated session.
// It must not trigger the account-switch epoch check or drop pending GETs.
function applyRotatedTokens({ access, refresh }) {
  if (!access || !refresh) throw new Error('Refresh did not return a complete token pair.')
  sessionStorage.setItem(ACCESS_KEY, access)
  sessionStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens() {
  authEpoch += 1
  sessionStorage.removeItem(ACCESS_KEY)
  sessionStorage.removeItem(REFRESH_KEY)
  pendingGets.clear()
}

async function parseResponse(response) {
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    try { return await response.json() }
    catch { return { message: 'The server returned an unreadable response.' } }
  }
  const text = await response.text()
  return text ? { message: text } : {}
}

async function doRefreshAccessToken() {
  const refresh = getRefreshToken()
  const epoch = authEpoch
  if (!refresh) return false

  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort('timeout'), safeTimeout(DEFAULT_TIMEOUT_MS))
  let response, body
  try {
    response = await fetch(`${API_BASE}/auth/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      cache: 'no-store', redirect: 'error',
      signal: controller.signal,
      body: JSON.stringify({ refresh }),
    })
    if (!response.ok) return false
    body = await response.json()
    if (controller.signal.aborted) return false
  } catch {
    return false
  } finally { clearTimeout(timeout) }
  if (!body?.access || !body?.refresh || epoch !== authEpoch || refresh !== getRefreshToken()) return false
  applyRotatedTokens({ access: body.access, refresh: body.refresh })
  return true
}

async function refreshAccessToken() {
  if (!refreshPromise || refreshEpoch !== authEpoch) {
    const epoch = authEpoch
    refreshEpoch = epoch
    const pending = doRefreshAccessToken()
    const wrapped = pending.finally(() => {
      if (refreshPromise === wrapped) refreshPromise = null
    })
    refreshPromise = wrapped
  }
  return refreshPromise
}

function makeClientError(message, { status = 0, code = null, kind = 'client', body = null, serverMessage = '', oracleCode = null } = {}) {
  const error = new Error(message)
  error.status = status
  error.code = code
  error.kind = kind
  error.body = body
  error.serverMessage = serverMessage
  error.oracleCode = oracleCode
  return error
}

function safeTimeout(value) {
  const n = Number(value)
  return Number.isFinite(n) && n > 0 ? Math.min(n, 300000) : 20000
}

function combineAbortSignals(controller, externalSignal) {
  if (!externalSignal) return () => {}
  const abort = () => controller.abort('external-cancel')
  if (externalSignal.aborted) { abort(); return () => {} }
  externalSignal.addEventListener('abort', abort, { once: true })
  return () => externalSignal.removeEventListener('abort', abort)
}

export function request(path, options = {}, retry = true) {
  const method = String(options.method || 'GET').toUpperCase()
  const canCombine = retry && method === 'GET' &&
    Object.keys(options).every(key => key === 'method')
  if (!canCombine) return performRequest(path, options, retry)

  // Keep requests scoped to the same login and token generation.
  const url = trustedApiUrl(API_BASE, path)
  const key = `${authEpoch}\u0000${getAccessToken() || ''}\u0000${url}`
  if (pendingGets.has(key)) return pendingGets.get(key)
  const job = performRequest(path, options, retry)
  pendingGets.set(key, job)
  // Cleanup for both resolve and reject without creating an unhandled promise.
  void job.then(
    () => { if (pendingGets.get(key) === job) pendingGets.delete(key) },
    () => { if (pendingGets.get(key) === job) pendingGets.delete(key) },
  )
  return job
}

async function performRequest(path, options = {}, retry = true) {
  const url = trustedApiUrl(API_BASE, path)
  if (options.signal?.aborted) throw makeClientError('The request was cancelled.', { kind: 'cancelled' })
  const headers = new Headers(options.headers || {})
  const access = getAccessToken()
  const requestEpoch = authEpoch

  if (access) headers.set('Authorization', `Bearer ${access}`)
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const controller = new AbortController()
  const detach = combineAbortSignals(controller, options.signal)
  const timeoutMs = safeTimeout(options.timeoutMs ?? DEFAULT_TIMEOUT_MS)
  const timeout = setTimeout(() => controller.abort('timeout'), timeoutMs)

  let response, body
  try {
    response = await fetch(url, { ...options, headers, cache: 'no-store', redirect: 'error', signal: controller.signal })
    body = await parseResponse(response)
    if (controller.signal.aborted) throw new Error('Request aborted')
  } catch (cause) {
    const timedOut = controller.signal.aborted && controller.signal.reason === 'timeout'
    if (timedOut) {
      throw makeClientError('The request took too long. Please try again.', { status: 408, kind: 'timeout' })
    }
    if (controller.signal.aborted || cause?.name === 'AbortError') {
      throw makeClientError('The request was cancelled.', { kind: 'cancelled' })
    }
    throw makeClientError(
      navigator.onLine === false
        ? 'You appear to be offline. Check your internet connection and try again.'
        : 'Could not reach the EduSphere backend. Make sure the Django server is running and try again.',
      { kind: 'network' },
    )
  } finally { clearTimeout(timeout); detach() }
  // A response from the previous logged-in account must not be delivered to
  // the new account or trigger a refresh/re-login on its behalf.
  if (requestEpoch !== authEpoch) {
    throw makeClientError('The signed-in account changed. Retry the request.', { kind: 'cancelled' })
  }


  if (response.status === 401 && retry && getRefreshToken()) {
    // A delayed 401 can refer to a token that another request already rotated.
    // Reuse that rotation rather than consume another single-use refresh token.
    const current = getAccessToken()
    const refreshed = (access && current && current !== access) || await refreshAccessToken()
    if (requestEpoch !== authEpoch) {
      throw makeClientError('The signed-in account changed. Retry the request.', { kind: 'cancelled' })
    }
    if (options.signal?.aborted) throw makeClientError('The request was cancelled.', { kind: 'cancelled' })
    if (refreshed) return request(path, options, false)
  }

  if (!response.ok) {
    const normalized = normalizeApiError({ body, status: response.status, fallback: `Request failed (${response.status})` })
    const error = makeClientError(normalized.message, {
      status: response.status,
      code: normalized.backendCode,
      kind: response.status >= 500 ? 'server' : 'api',
      body,
      serverMessage: normalized.serverMessage,
      oracleCode: normalized.oracleCode,
    })
    if (response.status === 401) {
      clearTokens()
      window.dispatchEvent(new CustomEvent('edusphere:auth-expired'))
    }
    throw error
  }

  return body
}

export function unwrap(body) {
  if (body && typeof body === 'object' && Object.prototype.hasOwnProperty.call(body, 'success') && Object.prototype.hasOwnProperty.call(body, 'data')) {
    return body.data
  }
  return body
}

export { API_BASE }


/** Download private exports with the same origin, refresh and account protections. */
export async function requestBlob(path, retry = true) {
  const url = trustedApiUrl(API_BASE, path)
  const epoch = authEpoch
  const access = getAccessToken()
  if (!access) throw makeClientError('Sign in before downloading.', { status: 401 })
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort('timeout'), safeTimeout(DEFAULT_TIMEOUT_MS))
  let response, blob
  try {
    response = await fetch(url, {
      method: 'GET', cache: 'no-store', redirect: 'error', signal: controller.signal,
      headers: { Authorization: `Bearer ${access}` },
    })
    if (response.ok) blob = await response.blob()
    if (controller.signal.aborted) throw new Error('Download aborted')
  } catch (cause) {
    if (controller.signal.aborted) throw makeClientError('The download took too long.', {status:408,kind:'timeout'})
    throw cause
  } finally {
    clearTimeout(timeout)
  }
  if (authEpoch !== epoch) throw makeClientError('Account changed during download.', { kind: 'cancelled' })
  if (response.status === 401 && retry && getRefreshToken()) {
    // A delayed 401 can refer to a token that another request already rotated.
    // Reuse that rotation rather than consume another single-use refresh token.
    const current = getAccessToken()
    const refreshed = (access && current && current !== access) || await refreshAccessToken()
    if (authEpoch !== epoch) throw makeClientError('Account changed during download.', { kind: 'cancelled' })
    if (refreshed) return requestBlob(path, false)
  }
  if (!response.ok) throw makeClientError(`Download denied (${response.status}).`, { status: response.status })
  if (authEpoch !== epoch) throw makeClientError('Account changed during download.', { kind: 'cancelled' })
  return blob
}

/** Best-effort remote logout. The client always clears local credentials. */
export function revokeCurrentSessionOnExit() {
  const access = getAccessToken()
  if (!access) return
  // Keepalive allows the revocation request to finish during navigation.
  // The server may be unreachable; callers must clear local state regardless.
  void fetch(trustedApiUrl(API_BASE, '/auth/logout/'), {
    method: 'POST', cache: 'no-store', redirect: 'error', keepalive: true,
    headers: { Authorization: `Bearer ${access}` },
  }).catch(() => {})
}
