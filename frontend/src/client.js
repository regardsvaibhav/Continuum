// Hosted OAuth + PKCE and Cognito SRP use the same scoped access-token session.
let settings
let localRole = sessionStorage.getItem('ci.role') || 'planner'
const here = location.origin + '/'
const b64 = (bytes) =>
  btoa(String.fromCharCode(...bytes))
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replace(/=+$/, '')
const random = () => b64(crypto.getRandomValues(new Uint8Array(48)))
export const requestId = () => crypto.randomUUID()
const loginHost = () => settings.login
export const isLocal = () => !settings?.login && ['localhost', '127.0.0.1'].includes(location.hostname)

export async function start() {
  const response = await fetch('/config.json', { cache: 'no-store' })
  try {
    settings = await response.json()
  } catch {
    settings = { apiUrl: 'http://127.0.0.1:8787' }
  }
  if (isLocal()) return true
  if (!settings.login || !settings.clientId) throw Error('Workspace authentication is not configured.')
  const params = new URLSearchParams(location.search)
  const code = params.get('code')
  if (code) {
    const state = sessionStorage.getItem('ci.state')
    const verifier = sessionStorage.getItem('ci.verifier')
    history.replaceState({}, '', here)
    sessionStorage.removeItem('ci.state')
    sessionStorage.removeItem('ci.verifier')
    if (!state || params.get('state') !== state || !verifier)
      throw Error('Expired sign-in. Please sign in again.')
    const r = await fetch(loginHost() + '/oauth2/token', {
      method: 'POST',
      body: new URLSearchParams({
        grant_type: 'authorization_code',
        client_id: settings.clientId,
        redirect_uri: here,
        code_verifier: verifier,
        code,
      }),
    })
    const data = await r.json()
    if (!data.access_token) throw Error('Sign-in failed. Please try again.')
    sessionStorage.setItem('ci.token', data.access_token)
    sessionStorage.setItem('ci.expires', String(Date.now() + data.expires_in * 1000))
  }
  return !!sessionStorage.getItem('ci.token') && Number(sessionStorage.getItem('ci.expires')) > Date.now()
}
export function accountConfig() {
  return { userPoolId: settings.userPoolId, userPoolClientId: settings.clientId }
}
export function startDirectSession(accessToken) {
  if (!accessToken?.payload?.exp || accessToken.payload.token_use !== 'access') throw Error('Sign in again.')
  sessionStorage.setItem('ci.token', accessToken.toString())
  sessionStorage.setItem('ci.expires', String(accessToken.payload.exp * 1000))
  sessionStorage.setItem('ci.direct', '1')
  location.reload()
}
export async function signIn() {
  sessionStorage.removeItem('ci.direct')
  const state = random(),
    verifier = random()
  const challenge = b64(
    new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))),
  )
  sessionStorage.setItem('ci.state', state)
  sessionStorage.setItem('ci.verifier', verifier)
  location.assign(
    loginHost() +
      '/oauth2/authorize?' +
      new URLSearchParams({
        client_id: settings.clientId,
        scope: 'openid',
        response_type: 'code',
        redirect_uri: here,
        state,
        code_challenge: challenge,
        code_challenge_method: 'S256',
      }),
  )
}
export function returnToLogin() {
  for (const key of ['token', 'expires', 'direct', 'state', 'verifier']) sessionStorage.removeItem('ci.' + key)
  location.replace(here)
}
export function signOut() {
  if (sessionStorage.getItem('ci.direct')) return returnToLogin()
  sessionStorage.removeItem('ci.token')
  sessionStorage.removeItem('ci.expires')
  location.assign(
    loginHost() + '/logout?' + new URLSearchParams({ client_id: settings.clientId, logout_uri: here }),
  )
}
export function changeRole(role) {
  sessionStorage.setItem('ci.role', role)
  location.reload()
}
export async function query(path, data = {}, post = false) {
  const headers = isLocal()
    ? { 'x-officer': localRole }
    : { Authorization: 'Bearer ' + sessionStorage.getItem('ci.token') }
  if (post) headers['Content-Type'] = 'application/json'
  const response = await fetch(
    settings.apiUrl + '/v2/' + path + (post ? '' : '?' + new URLSearchParams(data)),
    {
      method: post ? 'POST' : 'GET',
      headers,
      body: post ? JSON.stringify(data) : undefined,
      cache: 'no-store',
    },
  )
  if (response.status === 401) {
    sessionStorage.removeItem('ci.token')
    throw Error('Session expired. Sign in again.')
  }
  const result = await response.json()
  if (!response.ok)
    throw Object.assign(Error(result.message || 'Request failed'), { status: response.status })
  return result
}
export const post = (path, data) => query(path, data, true)
export const fmt = (n) => (n == null ? '—' : Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 }))
export const stamp = (t) =>
  new Date(t).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
