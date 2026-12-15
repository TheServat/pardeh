import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { setLocale } from '../i18n'
import { createLanFirewall, type FirewallBackend, type FirewallReport } from '../lib/lanFirewall'

const report = (over: Partial<FirewallReport> = {}): FirewallReport => ({ status: 'blocked', issues: ['no_allow_rule'], platform: 'windows', can_fix: true, port: 47865, error: null, ...over })
let current = report()
const backend: FirewallBackend = {
  check: vi.fn(async () => ({ result: 'report' as const, report: current })),
  fix: vi.fn(async () => ({ result: 'applied' as const, report: report({ status: 'ok', issues: [] }) })),
  openNetworkSettings: vi.fn(async () => undefined),
}
const fw = createLanFirewall(backend)
vi.mock('../lib/lanFirewall', async (orig) => ({ ...(await orig<typeof import('../lib/lanFirewall')>()), get lanFirewall() { return fw } }))
import LanFirewallBanner from './LanFirewallBanner.vue'
import LanFirewallPanel from './LanFirewallPanel.vue'

vi.mock('../api', () => ({ api: { lan: vi.fn(async () => ({ enabled: true, listening: true, port: 47865 })) } }))

const open = async (r: FirewallReport) => { current = r; fw.reset(); await fw.check(47865) }
beforeEach(() => { setLocale('en'); fw.dismissed.value = false; vi.mocked(backend.fix).mockClear(); vi.mocked(backend.openNetworkSettings).mockClear() })

describe('LanFirewallPanel states', () => {
  it('shows ok', async () => {
    await open(report({ status: 'ok', issues: [], can_fix: false }))
    const w = mount(LanFirewallPanel, { props: { port: 47865 } })
    expect(w.find('[data-testid=lanfw-ok]').exists()).toBe(true); expect(w.find('[data-testid=lanfw-allow]').exists()).toBe(false)
  })

  it('offers the one-click allow when a rule is missing, and shows the re-check result', async () => {
    await open(report())
    const w = mount(LanFirewallPanel, { props: { port: 47865 } })
    expect(w.find('[data-issue=no_allow_rule]').exists()).toBe(true)
    await w.get('[data-testid=lanfw-allow]').trigger('click'); await flushPromises()
    expect(backend.fix).toHaveBeenCalledWith(47865, false)
    expect(w.get('[data-testid=lanfw-result]').text()).toContain('Done')
    expect(w.find('[data-testid=lanfw-ok]').exists()).toBe(true)
  })

  it('explains a removed block rule', async () => {
    await open(report({ issues: ['block_rule', 'no_allow_rule'] }))
    expect(mount(LanFirewallPanel, { props: { port: 47865 } }).get('[data-issue=block_rule]').text()).toContain('block')
  })

  it('on a public network points to network settings and only allows public after a warning and a second click', async () => {
    await open(report({ issues: ['public_network', 'no_allow_rule'] }))
    const w = mount(LanFirewallPanel, { props: { port: 47865 } })
    await w.get('[data-testid=lanfw-network-settings]').trigger('click')
    expect(backend.openNetworkSettings).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid=lanfw-public-warning]').exists()).toBe(false)
    await w.get('[data-testid=lanfw-public]').trigger('click')
    expect(w.get('[data-testid=lanfw-public-warning]').text()).toContain('Warning')
    expect(backend.fix).not.toHaveBeenCalled()                       // never silently allowed on Public
    await w.get('[data-testid=lanfw-public-confirm]').trigger('click'); await flushPromises()
    expect(backend.fix).toHaveBeenCalledWith(47865, true)
  })

  it('shows the manual steps with the port when the user declines UAC', async () => {
    await open(report())
    vi.mocked(backend.fix).mockResolvedValueOnce({ result: 'declined', report: report() })
    const w = mount(LanFirewallPanel, { props: { port: 47865 } })
    await w.get('[data-testid=lanfw-allow]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid=lanfw-result]').text()).toContain('declined')
    expect(w.get('[data-testid=lanfw-manual]').text()).toContain('localport=47865')
  })

  it('shows a failed fix with its reason', async () => {
    await open(report())
    vi.mocked(backend.fix).mockResolvedValueOnce({ result: 'failed', message: 'exit code 3', report: report() })
    const w = mount(LanFirewallPanel, { props: { port: 47865 } })
    await w.get('[data-testid=lanfw-allow]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid=lanfw-failed]').text()).toContain('exit code 3')
  })

  it('shows guidance only on macOS', async () => {
    await open(report({ status: 'guidance', issues: ['manual_firewall'], platform: 'macos', can_fix: false }))
    const w = mount(LanFirewallPanel, { props: { port: 47865 } })
    expect(w.find('[data-testid=lanfw-allow]').exists()).toBe(false); expect(w.get('[data-testid=lanfw-manual]').text()).toContain('System Settings')
  })

  it('shows persian text in the persian interface', async () => {
    setLocale('fa'); await open(report())
    expect(mount(LanFirewallPanel, { props: { port: 47865 } }).get('[data-testid=lanfw-allow]').text()).toContain('اجازه')
  })
})

describe('LanFirewallBanner', () => {
  it('appears only when blocked, and can be dismissed', async () => {
    await open(report({ status: 'ok', issues: [], can_fix: false }))
    const w = mount(LanFirewallBanner, { global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } }); await flushPromises()
    expect(w.find('[data-testid=lanfw-banner]').exists()).toBe(false)
    current = report(); await fw.check(47865); await flushPromises()
    expect(w.find('[data-testid=lanfw-banner]').exists()).toBe(true)
    await w.get('[data-testid=lanfw-banner-dismiss]').trigger('click')
    expect(w.find('[data-testid=lanfw-banner]').exists()).toBe(false)
  })
})
