import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import type { HubStatus } from '../types'

/**
 * One poller of the Pisheyar Hub status for the whole UI (Settings account card and the header sync icon share it).
 * Reference counted: it polls only while some component is mounted and forgets its state with the last one.
 * Newest answer wins (an older, slower response never overwrites a newer one); a failed poll keeps the last known
 * status, because the engine being down is already shown by the connection status.
 */
const status = ref<HubStatus | null>(null)
const now = ref(Date.now() / 1000)
let users = 0
let ctl: AbortController | null = null
let seq = 0
let timer = 0

async function refresh(): Promise<void> {
  ctl?.abort(); ctl = new AbortController()
  const mine = ++seq
  try {
    const s = await api.hubStatus(ctl.signal)
    if (mine === seq && users > 0) { status.value = s; now.value = Date.now() / 1000 }
  } catch { /* keep the last status */ }
  if (users > 0 && mine === seq) schedule()
}
function schedule(): void {
  clearTimeout(timer)
  const fast = status.value?.signin.phase === 'pending' || status.value?.sync.state === 'syncing'
  timer = window.setTimeout(() => { void refresh() }, fast ? 2000 : 15000)
}
function acquire(): void { if (users++ === 0) void refresh() }
function release(): void {
  if (--users > 0) return
  seq++; ctl?.abort(); clearTimeout(timer); status.value = null
}

export function useHubStatus() {
  onMounted(acquire)
  onBeforeUnmount(release)
  return { status, now, refresh }
}
