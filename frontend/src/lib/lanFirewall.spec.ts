import { describe, expect, it, vi } from 'vitest'
import { createLanFirewall, manualCommand, type CheckOutcome, type FirewallBackend, type FirewallReport, type FixOutcome } from './lanFirewall'

const report = (over: Partial<FirewallReport> = {}): FirewallReport => ({ status: 'blocked', issues: ['no_allow_rule'], platform: 'windows', can_fix: true, port: 47865, error: null, ...over })
const deferred = <T>() => { let resolve!: (v: T) => void; const promise = new Promise<T>((r) => { resolve = r }); return { promise, resolve } }
const backend = (over: Partial<FirewallBackend> = {}): FirewallBackend => ({
  check: vi.fn(async (): Promise<CheckOutcome> => ({ result: 'report', report: report() })),
  fix: vi.fn(async (): Promise<FixOutcome> => ({ result: 'applied', report: report({ status: 'ok', issues: [] }) })),
  openNetworkSettings: vi.fn(async () => undefined), ...over,
})

describe('lan firewall state', () => {
  it('does nothing outside the desktop shell', async () => {
    const fw = createLanFirewall(null)
    await fw.check(47865); await fw.fix(47865)
    expect(fw.enabled).toBe(false); expect(fw.report.value).toBeNull()
  })

  it('shows a blocked report and clears it again', async () => {
    const fw = createLanFirewall(backend())
    await fw.check(47865)
    expect(fw.blocked.value).toBe(true); expect(fw.publicNetwork.value).toBe(false); expect(fw.checking.value).toBe(false)
    fw.reset(); expect(fw.report.value).toBeNull()
  })

  it('knows a public network from the issue list', async () => {
    const fw = createLanFirewall(backend({ check: async () => ({ result: 'report', report: report({ issues: ['public_network', 'no_allow_rule'] }) }) }))
    await fw.check(1)
    expect(fw.publicNetwork.value).toBe(true)
  })

  it('ignores an older answer that arrives after a newer one', async () => {
    const slow = deferred<CheckOutcome>()
    const calls = [slow.promise, Promise.resolve<CheckOutcome>({ result: 'report', report: report({ status: 'ok', issues: [] }) })]
    const fw = createLanguageFirewall(calls)
    const first = fw.check(1); const second = fw.check(1)
    await second
    slow.resolve({ result: 'report', report: report() })
    await first
    expect(fw.report.value?.status).toBe('ok')            // the late "blocked" did not overwrite the newer state
    expect(fw.checking.value).toBe(false)
  })

  it('drops an answer the shell itself marks as stale', async () => {
    const fw = createLanguageFirewall([Promise.resolve<CheckOutcome>({ result: 'stale' })])
    await fw.check(1)
    expect(fw.report.value).toBeNull()
  })

  it('runs one fix at a time and shares it with a second click', async () => {
    const gate = deferred<FixOutcome>()
    const b = backend({ fix: vi.fn(() => gate.promise) })
    const fw = createLanFirewall(b)
    const a = fw.fix(47865); const again = fw.fix(47865)
    expect(fw.fixing.value).toBe(true)
    gate.resolve({ result: 'applied', report: report({ status: 'ok', issues: [] }) })
    await Promise.all([a, again])
    expect(b.fix).toHaveBeenCalledTimes(1)
    expect(fw.fixing.value).toBe(false); expect(fw.result.value).toBe('applied'); expect(fw.report.value?.status).toBe('ok')
  })

  it('passes the explicit public choice only when asked', async () => {
    const b = backend(); const fw = createLanFirewall(b)
    await fw.fix(47865); await fw.fix(47865, true)
    expect(vi.mocked(b.fix).mock.calls.map((c) => c[1])).toEqual([false, true])
  })

  it('keeps the blocked state and offers manual steps when the prompt is declined', async () => {
    const fw = createLanFirewall(backend({ fix: async () => ({ result: 'declined', report: report() }) }))
    await fw.fix(47865)
    expect(fw.result.value).toBe('declined'); expect(fw.blocked.value).toBe(true); expect(fw.manual.value).toBe(true)
  })

  it('reports a failed fix with its message, and survives a thrown error', async () => {
    const fw = createLanFirewall(backend({ fix: async () => ({ result: 'failed', message: 'exit code 3', report: report() }) }))
    await fw.fix(1)
    expect(fw.result.value).toBe('failed'); expect(fw.failure.value).toBe('exit code 3')
    const boom = createLanFirewall(backend({ fix: async () => { throw new Error('ipc') } }))
    await boom.fix(1)
    expect(boom.result.value).toBe('failed'); expect(boom.fixing.value).toBe(false)
  })

  it('a check that began before a fix cannot overwrite the fix result', async () => {
    const slow = deferred<CheckOutcome>()
    const b = backend({ check: vi.fn(() => slow.promise) })
    const fw = createLanFirewall(b)
    const old = fw.check(1)
    await fw.fix(1)
    slow.resolve({ result: 'report', report: report() })
    await old
    expect(fw.report.value?.status).toBe('ok')
  })

  it('shows guidance on macOS and Linux without an automatic fix', async () => {
    const fw = createLanFirewall(backend({ check: async () => ({ result: 'report', report: report({ status: 'guidance', issues: ['manual_firewall'], platform: 'macos', can_fix: false }) }) }))
    await fw.check(1)
    expect(fw.blocked.value).toBe(false); expect(fw.manual.value).toBe(true)
  })

  it('builds the manual command from the port only', () => {
    expect(manualCommand(47865)).toContain('localport=47865')
    expect(manualCommand(47865.9)).toContain('localport=47865 ')
  })
})

/** A backend whose successive checks return the given promises, in call order. */
function createLanguageFirewall(answers: Promise<CheckOutcome>[]) {
  let i = 0
  return createLanFirewall(backend({ check: vi.fn(() => answers[Math.min(i++, answers.length - 1)]) }))
}
