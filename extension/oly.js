// Pairing and sending logic shared by the background worker and the popup. No browser globals: everything is injected,
// so it is tested with plain node (pairing.test.mjs).
import { toNetscape } from './netscape.js'

export const PAIR_PATH = '/oly-pair'
const TIMEOUT_MS = 8000

/** Port of the engine when `url` is exactly the Pisheyar pairing page on 127.0.0.1 (the only page allowed to pair), else null. */
export function pairingPort(url) {
  let u
  try { u = new URL(url) } catch { return null }
  const port = Number(u.port)
  if (u.protocol !== 'http:' || u.hostname !== '127.0.0.1' || u.pathname !== PAIR_PATH || !(port > 0 && port < 65536)) return null
  return port
}

/** Trade the one-time code for the pairing token. Throws 'refused', 'throttled' or 'unreachable'. */
export async function redeem(fetchFn, port, code) {
  let res
  try {
    res = await fetchFn(`http://127.0.0.1:${port}/api/cookies/redeem`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }), signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch { throw new Error('unreachable') }
  if (res.status === 429) throw new Error('throttled')
  if (!res.ok) throw new Error('refused')
  const body = await res.json()
  if (body?.app !== 'oly' || typeof body.token !== 'string' || !body.token) throw new Error('refused')  // not an Pisheyar engine
  return body.token
}

/**
 * What the engine at `port` says about itself, or null when nothing Pisheyar answers there. `preferred` is the stable port the
 * desktop app tries first on every start (differs from `port` while a fallback port is in use).
 */
export async function probeEngine(fetchFn, port) {
  if (!(port > 0 && port < 65536)) return null
  try {
    const res = await fetchFn(`http://127.0.0.1:${port}/api/health`, { signal: AbortSignal.timeout(TIMEOUT_MS) })
    if (!res.ok) return null
    const body = await res.json()
    if (body?.status !== 'ok' || typeof body.version !== 'string') return null  // not an Pisheyar engine
    const preferred = Number(body.preferred_port)
    return { port, preferred: preferred > 0 && preferred < 65536 ? preferred : port }
  } catch { return null }
}

/**
 * Find the engine again after an Pisheyar restart without pairing again: try the stored port, then the stable preferred port
 * remembered at pairing. Returns { port, preferred } of the first that answers (and stores it), or null.
 */
export async function findEngine(api, fetchFn, saved) {
  for (const candidate of new Set([saved?.port, saved?.preferred])) {
    const found = await probeEngine(fetchFn, Number(candidate))
    if (found) {
      if (found.port !== saved.port || found.preferred !== saved.preferred) await api.storage.local.set({ port: found.port, preferred: found.preferred })
      return found
    }
  }
  return null
}

/** Read the YouTube/Google cookies and send them to the engine. Returns the count. */
export async function sendCookies(api, fetchFn, port, token) {
  const all = [...(await api.cookies.getAll({ domain: 'youtube.com' })), ...(await api.cookies.getAll({ domain: 'google.com' }))]
  let res
  try {
    res = await fetchFn(`http://127.0.0.1:${port}/api/cookies`, {
      method: 'POST', headers: { 'Content-Type': 'text/plain', 'X-Pardeh-Token': token }, body: toNetscape(all), signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch { throw new Error('unreachable') }
  if (res.status === 403) throw new Error('forbidden')
  if (res.status === 429) throw new Error('throttled')
  if (!res.ok) throw new Error(`http${res.status}`)
  return (await res.json()).count
}

/** Whole automatic pairing: validate the sender, redeem once, remember the token and port, send the cookies. */
export async function pairFromPage(api, fetchFn, sender, code) {
  const port = pairingPort(sender?.url)  // the port comes from the page's own address, never from the message
  if (port === null || sender.id !== api.runtime.id || typeof code !== 'string' || !code || code.length > 200) return { ok: false, error: 'refused' }
  try {
    const token = await redeem(fetchFn, port, code)
    const engine = await probeEngine(fetchFn, port)  // remember the stable port too, for the next start
    await api.storage.local.set({ token, port, preferred: engine?.preferred ?? port })
    try { await sendCookies(api, fetchFn, port, token); return { ok: true, sent: true } } catch { return { ok: true, sent: false } }
  } catch (e) { return { ok: false, error: e.message } }
}
