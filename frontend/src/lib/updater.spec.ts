import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CHECK_EVERY_MS, FIRST_CHECK_MS, createUpdater, percent, type UpdateBackend, type UpdateBody, type UpdateSnapshot } from './updater'

const INFO = { version: '0.2.0', notes: 'Faster', date: null }
const OFFLINE = { stage: 'check', kind: 'offline', message: 'no network' } as const

/** A tiny stand-in for the shell: it owns `seq` and the phase, like the Rust state machine. */
function fakeShell(opts: { found?: boolean; checkFails?: boolean; downloadFails?: boolean } = {}) {
  let seq = 0
  let snap: UpdateSnapshot = { seq, phase: 'idle' }
  const set = (s: UpdateBody): UpdateSnapshot => (snap = { ...s, seq: ++seq } as UpdateSnapshot)
  const calls = { check: 0, download: 0, install: 0, state: 0 }
  const backend: UpdateBackend = {
    state: async () => { calls.state++; return snap },
    check: async () => {
      calls.check++
      if (opts.checkFails) return set({ phase: 'failed', failure: OFFLINE, info: null })
      return set(opts.found === false ? { phase: 'up_to_date' } : { phase: 'available', info: INFO })
    },
    download: async () => {
      calls.download++
      if (opts.downloadFails) return set({ phase: 'failed', failure: { stage: 'download', kind: 'other', message: 'cut' }, info: INFO })
      return set({ phase: 'downloading', info: INFO, received: 0, total: 100 })
    },
    install: async () => { calls.install++; return set({ phase: 'installing', info: INFO }) },
  }
  return { backend, calls, set, get snap() { return snap } }
}
const mk = (shell: ReturnType<typeof fakeShell>, over: Partial<Parameters<typeof createUpdater>[1]> = {}) =>
  createUpdater(shell.backend, { autoDownload: () => false, blockers: () => [], random: () => 0, ...over })

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers() })

describe('updater', () => {
  it('is inert without a desktop shell', async () => {
    const up = createUpdater(null, { autoDownload: () => true, blockers: () => [] })
    await up.check(); up.requestInstall(); up.start()
    expect(up.enabled).toBe(false)
    expect(up.bannerPhase.value).toBeNull()
  })

  it('checks quietly after a delay, then every few hours', async () => {
    const shell = fakeShell({ found: false }); const up = mk(shell); up.start()
    await vi.advanceTimersByTimeAsync(FIRST_CHECK_MS - 1); expect(shell.calls.check).toBe(0)
    await vi.advanceTimersByTimeAsync(1); expect(shell.calls.check).toBe(1)
    await vi.advanceTimersByTimeAsync(CHECK_EVERY_MS); expect(shell.calls.check).toBe(2)
    up.stop()
    await vi.advanceTimersByTimeAsync(CHECK_EVERY_MS * 2); expect(shell.calls.check).toBe(2)
  })

  it('offline: a failed check shows nothing (no banner, no throw)', async () => {
    const shell = fakeShell({ checkFails: true }); const up = mk(shell)
    await up.check()
    expect(up.snapshot.value.phase).toBe('failed')
    expect(up.bannerPhase.value).toBeNull()
  })

  it('a rejected shell call keeps the last state and stays silent', async () => {
    const shell = fakeShell(); shell.backend.check = () => Promise.reject(new Error('ipc down'))
    const up = mk(shell)
    await expect(up.check()).resolves.toBeUndefined()
    expect(up.snapshot.value.phase).toBe('idle')
  })

  it('single flight: parallel checks and downloads share one run', async () => {
    const shell = fakeShell(); const up = mk(shell)
    await Promise.all([up.check(), up.check(), up.check()])
    expect(shell.calls.check).toBe(1)
    await Promise.all([up.download(), up.download()])
    expect(shell.calls.download).toBe(1)
  })

  it('shows the update, then progress, then ready', async () => {
    const shell = fakeShell(); const up = mk(shell)
    await up.check(); expect(up.bannerPhase.value).toBe('available'); expect(up.info.value?.version).toBe('0.2.0')
    await up.download(); expect(up.bannerPhase.value).toBe('downloading')
    shell.set({ phase: 'downloading', info: INFO, received: 40, total: 100 }); await up.sync()
    expect(percent(up.snapshot.value)).toBe(40)
    shell.set({ phase: 'ready', info: INFO }); await up.sync()
    expect(up.bannerPhase.value).toBe('ready')
  })

  it('ignores a stale snapshot that arrives after a newer one', async () => {
    const shell = fakeShell(); const up = mk(shell)
    await up.check()
    const stale = shell.snap
    shell.set({ phase: 'ready', info: INFO }); await up.sync()
    shell.backend.state = async () => stale
    await up.sync()
    expect(up.snapshot.value.phase).toBe('ready')
  })

  it('downloads by itself only when the setting is on', async () => {
    const on = fakeShell(); await mk(on, { autoDownload: () => true }).check()
    expect(on.calls.download).toBe(1)
    const off = fakeShell(); await mk(off, { autoDownload: () => false }).check()
    expect(off.calls.download).toBe(0)
  })

  it('a failed download keeps the update known and can be retried', async () => {
    const shell = fakeShell({ downloadFails: true }); const up = mk(shell)
    await up.check(); await up.download()
    expect(up.bannerPhase.value).toBe('failed')
    expect(up.failure.value?.stage).toBe('download')
    expect(up.info.value?.version).toBe('0.2.0')
  })

  it('Later hides the banner for that version only', async () => {
    const shell = fakeShell(); const up = mk(shell)
    await up.check(); up.postpone(); expect(up.bannerPhase.value).toBeNull()
    shell.set({ phase: 'available', info: { ...INFO, version: '0.3.0' } }); await up.sync()
    expect(up.bannerPhase.value).toBe('available')
  })

  it('installs at once when nothing is running', async () => {
    const shell = fakeShell(); const up = mk(shell)
    up.requestInstall(); await vi.advanceTimersByTimeAsync(0)
    expect(shell.calls.install).toBe(1)
  })

  it('asks first when jobs run or a video plays, and installs only after confirmation', async () => {
    const shell = fakeShell(); const up = mk(shell, { blockers: () => ['jobs', 'playback'] })
    up.requestInstall(); await vi.advanceTimersByTimeAsync(0)
    expect(up.pendingInstall.value).toEqual(['jobs', 'playback']); expect(shell.calls.install).toBe(0)
    up.cancelInstall(); expect(shell.calls.install).toBe(0)
    up.requestInstall(); up.confirmInstall(); await vi.advanceTimersByTimeAsync(0)
    expect(shell.calls.install).toBe(1); expect(up.pendingInstall.value).toBeNull()
  })

  it('a double click on restart installs once', async () => {
    const shell = fakeShell(); const up = mk(shell)
    up.requestInstall(); up.requestInstall(); await vi.advanceTimersByTimeAsync(0)
    expect(shell.calls.install).toBe(1)
  })

  it('syncs with the shell on a timer (tray-started checks, a second window)', async () => {
    const shell = fakeShell(); const up = mk(shell); up.start()
    shell.set({ phase: 'available', info: INFO })
    await vi.advanceTimersByTimeAsync(16_000)
    expect(up.bannerPhase.value).toBe('available')
    up.stop()
  })
})
