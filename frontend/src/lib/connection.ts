import { computed, ref } from 'vue'

/**
 * Connection state of the app: the local engine (API + event stream) and the internet, tracked separately.
 *
 * Engine: reported by the SSE stream and by API calls (reportBackendOk / reportBackendFail) and confirmed by a light
 * `/api/health` probe. The probe is single-flight, has a timeout, backs off exponentially with jitter while failing, runs
 * slowly while healthy, pauses while the tab is hidden and stops with `stopConnection()`. One failure means "reconnecting",
 * two in a row mean "disconnected". Nothing here ever shows a toast: the header icon and inline notes carry the state.
 *
 * Internet: `navigator.onLine` plus a fault flag that online-only features set when their request fails for network reasons;
 * the flag clears when the browser reports it is online again or when such a request succeeds.
 *
 * Site: whether pisheyar.com answers from this computer, asked from the engine (`/api/system/oly`, cached and single flight
 * there). Checked at most once a minute while the engine is up, at once when the browser comes back online or on
 * "Retry now"; a newer check aborts an older one, so a late answer never overwrites a newer state.
 */
export type Link = 'connected' | 'reconnecting' | 'disconnected'

const OK_INTERVAL = 20_000, BASE_RETRY = 2_000, MAX_RETRY = 30_000, PROBE_TIMEOUT = 4_000
const SITE_INTERVAL = 60_000, SITE_TIMEOUT = 8_000

export type Site = 'unknown' | 'reachable' | 'unreachable'
export const site = ref<Site>('unknown')
/** Which server answered (pisheyar.com, or the direct fallback when Cloudflare is blocked); null when none did. */
export const siteVia = ref<string | null>(null)
let siteAt = 0
let siteCtl: AbortController | null = null
let siteSeq = 0

export const backend = ref<Link>('connected')       // optimistic until the first probe says otherwise
export const browserOnline = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
const internetFault = ref(false)
export const internet = computed<'online' | 'offline'>(() => (browserOnline.value && !internetFault.value ? 'online' : 'offline'))
export const lastCheck = ref<number | null>(null)
/** Bumped each time the engine comes back; views watch it to reload what they could not load. */
export const engineRecoveries = ref(0)
/** Bumped each time the internet comes back; online-only features watch it to retry. */
export const internetRecoveries = ref(0)

let failures = 0
let timer: number | undefined
let ctl: AbortController | null = null
let seq = 0
let started = false

/** Delay before the next probe: slow while healthy, 2s doubling to 30s while failing, always with +-25% jitter. */
export function nextDelay(failed: number, rand: () => number = Math.random): number {
  const base = failed <= 0 ? OK_INTERVAL : Math.min(MAX_RETRY, BASE_RETRY * 2 ** (failed - 1))
  return Math.round(base * (0.75 + rand() * 0.5))
}

export function reportBackendOk(): void {
  const was = backend.value
  failures = 0; lastCheck.value = Date.now(); backend.value = 'connected'
  if (was !== 'connected') engineRecoveries.value++
}
export function reportBackendFail(): void {
  failures++; lastCheck.value = Date.now()
  backend.value = failures >= 2 ? 'disconnected' : 'reconnecting'
}
export function reportInternetFault(): void { internetFault.value = true }
export function reportInternetOk(): void { if (internetFault.value) { internetFault.value = false; internetRecoveries.value++ } }

/** True when an error means "could not reach the server" rather than "the server answered with an error". */
export function isNetworkError(e: unknown): boolean {
  return e instanceof TypeError || (e instanceof Error && e.name !== 'AbortError' && (e as { status?: number }).status === 0)
}

function schedule(ms: number): void {
  window.clearTimeout(timer)
  if (!started || document.hidden) return  // paused in the background; visibilitychange resumes it
  timer = window.setTimeout(() => { void probe() }, ms)
}

/** One health check. A newer probe aborts an older one, so a late answer can never overwrite a newer state. */
export async function probe(): Promise<void> {
  ctl?.abort()
  const mine = ++seq
  const c = ctl = new AbortController()
  const guard = window.setTimeout(() => c.abort(), PROBE_TIMEOUT)
  try {
    const res = await fetch('/api/health', { signal: c.signal, cache: 'no-store' })
    if (mine !== seq) return
    if (res.ok) { reportBackendOk(); void checkSite() } else reportBackendFail()
  } catch {
    if (mine !== seq) return
    reportBackendFail()
  } finally { window.clearTimeout(guard) }
  if (mine === seq) schedule(nextDelay(failures))
}

/** Ask the engine whether pisheyar.com is reachable. Offline browsers skip the request: the site cannot be reached then. */
export async function checkSite(force = false): Promise<void> {
  if (!browserOnline.value) { siteCtl?.abort(); siteSeq++; site.value = 'unreachable'; return }
  if (!force && Date.now() - siteAt < SITE_INTERVAL) return
  siteCtl?.abort()
  const mine = ++siteSeq
  const c = siteCtl = new AbortController()
  const guard = window.setTimeout(() => c.abort(), SITE_TIMEOUT)
  siteAt = Date.now()
  try {
    const res = await fetch(`/api/system/oly${force ? '?force=true' : ''}`, { signal: c.signal, cache: 'no-store' })
    if (mine !== siteSeq) return
    if (res.ok) {
      const body = await res.json() as { reachable: boolean; via?: string | null }
      if (mine !== siteSeq) return
      site.value = body.reachable ? 'reachable' : 'unreachable'
      siteVia.value = body.via ?? null
    }
    else if (res.status === 404) site.value = 'unknown'  // older engine without the check: say nothing rather than guess
    else site.value = 'unreachable'
  } catch {
    if (mine === siteSeq && !c.signal.aborted) site.value = 'unreachable'
  } finally { window.clearTimeout(guard) }
}

/** "Retry now" from the UI. */
export const retryNow = (): void => { void probe(); void checkSite(true) }

const onOnline = (): void => { browserOnline.value = true; internetFault.value = false; internetRecoveries.value++; void checkSite(true) }
const onOffline = (): void => { browserOnline.value = false; void checkSite() }
const onVisible = (): void => { if (!document.hidden) void probe(); else window.clearTimeout(timer) }

export function startConnection(): () => void {
  if (started) return stopConnection
  started = true
  window.addEventListener('online', onOnline); window.addEventListener('offline', onOffline)
  document.addEventListener('visibilitychange', onVisible)
  schedule(OK_INTERVAL)
  if (!document.hidden) void checkSite(true)  // hidden tabs stay silent; the first visible probe checks the site
  return stopConnection
}
export function stopConnection(): void {
  started = false; seq++; ctl?.abort(); ctl = null; window.clearTimeout(timer)
  siteSeq++; siteCtl?.abort(); siteCtl = null
  window.removeEventListener('online', onOnline); window.removeEventListener('offline', onOffline)
  document.removeEventListener('visibilitychange', onVisible)
}
/** Test helper: back to the initial state. */
export function resetConnection(): void {
  stopConnection(); failures = 0; backend.value = 'connected'; internetFault.value = false; lastCheck.value = null
  engineRecoveries.value = 0; internetRecoveries.value = 0; browserOnline.value = true
  site.value = 'unknown'; siteVia.value = null; siteAt = 0
}
