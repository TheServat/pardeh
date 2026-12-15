/**
 * Desktop self-update, page side. The shell (Rust) owns the real state machine and the signed download; this module
 * only mirrors its snapshots and decides *when* to ask:
 *  - a delayed first check at start and a quiet re-check every few hours (offline is silent),
 *  - single flight: concurrent check/download/install calls share one run, here and in the shell,
 *  - stale snapshots (an older `seq` arriving late) are dropped,
 *  - a found update downloads in the background when the setting is on; installing is always the user's click,
 *    and asks first when jobs run or something plays.
 */
import { computed, ref } from 'vue'
import { inDesktopShell, shellInvoke } from './desktop'

export interface UpdateInfo { version: string; notes: string; date: string | null }
export interface UpdateFailure { stage: 'check' | 'download' | 'install'; kind: 'offline' | 'signature' | 'other'; message: string }
export type UpdateBody =
  | { phase: 'idle' | 'checking' | 'up_to_date' }
  | { phase: 'available' | 'ready' | 'installing'; info: UpdateInfo }
  | { phase: 'downloading'; info: UpdateInfo; received: number; total: number | null }
  | { phase: 'failed'; failure: UpdateFailure; info: UpdateInfo | null }
export type UpdateSnapshot = UpdateBody & { seq: number }
export type Blocker = 'jobs' | 'playback'

/** What the shell offers; a test double implements the same four calls. */
export interface UpdateBackend { state(): Promise<UpdateSnapshot>; check(): Promise<UpdateSnapshot>; download(): Promise<UpdateSnapshot>; install(): Promise<UpdateSnapshot> }
export const shellBackend: UpdateBackend = {
  state: () => shellInvoke('update_state'), check: () => shellInvoke('update_check'),
  download: () => shellInvoke('update_download'), install: () => shellInvoke('update_install'),
}

export const FIRST_CHECK_MS = 60_000
export const CHECK_EVERY_MS = 6 * 3_600_000
const JITTER_MS = 20 * 60_000
const POLL_BUSY_MS = 1_000
const POLL_IDLE_MS = 15_000

export interface UpdaterDeps {
  autoDownload: () => boolean
  blockers: () => Blocker[]
  random?: () => number
}

export const percent = (s: UpdateSnapshot): number | null =>
  s.phase === 'downloading' && s.total ? Math.min(100, Math.floor((s.received / s.total) * 100)) : null

export function createUpdater(backend: UpdateBackend | null, deps: UpdaterDeps) {
  const snapshot = ref<UpdateSnapshot>({ seq: 0, phase: 'idle' })
  const dismissed = ref('')                                   // version the user postponed (banner hidden, still reachable in Settings)
  const pendingInstall = ref<Blocker[] | null>(null)          // set while the "jobs are running" question is open
  const enabled = backend !== null
  let checking: Promise<void> | null = null
  let downloading: Promise<void> | null = null
  let installing: Promise<void> | null = null
  let timers: { every?: ReturnType<typeof setTimeout>; poll?: ReturnType<typeof setTimeout> } = {}
  let running = false

  function adopt(next: UpdateSnapshot): void {
    if (next.seq <= snapshot.value.seq) return                // stale or identical: ignore
    const was = snapshot.value.phase
    snapshot.value = next
    if (next.phase === 'available' && was !== 'available' && deps.autoDownload()) void download()
  }
  const guarded = async (call: () => Promise<UpdateSnapshot>): Promise<void> => {
    try { adopt(await call()) } catch { /* the shell is unreachable or the call was refused: keep the last state, stay silent */ }
  }
  /** Re-read the shell's state (a tray-triggered check, a second window, a missed event). */
  const sync = (): Promise<void> => (backend ? guarded(() => backend.state()) : Promise.resolve())

  function single(slot: 'check' | 'download' | 'install', run: () => Promise<void>): Promise<void> {
    const cur = slot === 'check' ? checking : slot === 'download' ? downloading : installing
    if (cur) return cur
    const p = run().finally(() => { if (slot === 'check') checking = null; else if (slot === 'download') downloading = null; else installing = null })
    if (slot === 'check') checking = p; else if (slot === 'download') downloading = p; else installing = p
    return p
  }

  const check = (): Promise<void> => backend ? single('check', () => guarded(() => backend.check())) : Promise.resolve()
  const download = (): Promise<void> => backend ? single('download', async () => { await guarded(() => backend.download()); schedulePoll() }) : Promise.resolve()
  const installNow = (): Promise<void> => backend ? single('install', () => guarded(() => backend.install())) : Promise.resolve()

  /** The user pressed "restart to update": ask first when work would be interrupted. */
  function requestInstall(): void {
    const blockers = deps.blockers()
    if (blockers.length) pendingInstall.value = blockers
    else void installNow()
  }
  function confirmInstall(): void { pendingInstall.value = null; void installNow() }
  const cancelInstall = (): void => { pendingInstall.value = null }
  const postpone = (): void => { const s = snapshot.value; if ('info' in s && s.info) dismissed.value = s.info.version }

  const busy = (): boolean => ['checking', 'downloading', 'installing'].includes(snapshot.value.phase)
  function schedulePoll(): void {
    if (!running || timers.poll !== undefined) return
    timers.poll = setTimeout(async () => { timers.poll = undefined; await sync(); schedulePoll() }, busy() ? POLL_BUSY_MS : POLL_IDLE_MS)
  }
  function scheduleCheck(delay: number): void {
    timers.every = setTimeout(async () => { await check(); if (running) scheduleCheck(CHECK_EVERY_MS + (deps.random ?? Math.random)() * JITTER_MS) }, delay)
  }
  /** Begin the quiet schedule: first check after a short delay, then every few hours. Returns a stop function. */
  function start(): () => void {
    if (!enabled || running) return stop
    running = true
    void sync()
    scheduleCheck(FIRST_CHECK_MS)
    schedulePoll()
    return stop
  }
  function stop(): void {
    running = false
    clearTimeout(timers.every); clearTimeout(timers.poll)
    timers = {}
  }

  const info = computed(() => { const s = snapshot.value; return 'info' in s ? s.info : null })
  const failure = computed(() => (snapshot.value.phase === 'failed' ? snapshot.value.failure : null))
  /** Banner content: only things the user can act on. A failed (usually offline) check never shows. */
  const bannerPhase = computed<'available' | 'downloading' | 'ready' | 'installing' | 'failed' | null>(() => {
    const s = snapshot.value
    if (s.phase === 'failed') return s.failure.stage === 'check' || !s.info ? null : 'failed'
    if (s.phase === 'available' || s.phase === 'ready') return dismissed.value === s.info.version ? null : s.phase
    return s.phase === 'downloading' || s.phase === 'installing' ? s.phase : null
  })
  return { enabled, snapshot, info, failure, bannerPhase, pendingInstall, dismissed, check, download, requestInstall, confirmInstall, cancelInstall, postpone, sync, start, stop }
}

export type Updater = ReturnType<typeof createUpdater>
