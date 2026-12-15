/**
 * "Can a phone reach Pisheyar through this computer's firewall?" Page side of the desktop shell's firewall commands.
 *  - the shell reads the firewall (Windows: COM API; macOS/Linux: guidance only) and runs the one-click fix,
 *  - checks are sequenced: an older answer arriving after a newer request is dropped (here and in the shell),
 *  - one fix at a time: a second click while one runs shares the first run,
 *  - after a fix the shell's re-check is shown as the result.
 * In a plain browser (no shell) there is nothing to check and the state stays empty.
 */
import { computed, ref } from 'vue'
import { inDesktopShell, shellInvoke } from './desktop'

export type FirewallIssue = 'public_network' | 'block_rule' | 'foreign_block' | 'no_allow_rule' | 'manual_firewall'
export interface FirewallReport {
  status: 'ok' | 'blocked' | 'guidance' | 'unknown'; issues: FirewallIssue[]; platform: 'windows' | 'macos' | 'linux'
  can_fix: boolean; port: number; error: string | null
}
export type CheckOutcome = { result: 'report'; report: FirewallReport } | { result: 'stale' }
export type FixOutcome =
  | { result: 'applied' | 'declined'; report: FirewallReport } | { result: 'failed'; message: string; report: FirewallReport }
  | { result: 'busy' } | { result: 'unsupported' }
/** What the user last saw after pressing the button. */
export type FixResult = 'applied' | 'declined' | 'failed' | 'unsupported'

export interface FirewallBackend {
  check(port: number): Promise<CheckOutcome>
  fix(port: number, allowPublic: boolean): Promise<FixOutcome>
  openNetworkSettings(): Promise<void>
}
export const shellBackend: FirewallBackend = {
  check: (port) => shellInvoke('lan_firewall_check', { port }),
  fix: (port, allowPublic) => shellInvoke('lan_firewall_fix', { port, allowPublic }),
  openNetworkSettings: () => shellInvoke('open_network_settings'),
}

export function createLanFirewall(backend: FirewallBackend | null) {
  const report = ref<FirewallReport | null>(null)
  const checking = ref(false)
  const fixing = ref(false)
  const result = ref<FixResult | null>(null)
  const failure = ref('')
  const dismissed = ref(false)                      // the banner was closed for this session; Settings still shows the state
  const enabled = backend !== null
  let seq = 0                                       // latest request wins; also bumped by a fix
  let running: Promise<void> | null = null

  async function check(port: number): Promise<void> {
    if (!backend) return
    const mine = ++seq
    checking.value = true
    try {
      const out = await backend.check(port)
      if (mine === seq && out.result === 'report') report.value = out.report
    } catch (e) {
      if (mine === seq) report.value = { status: 'unknown', issues: [], platform: 'windows', can_fix: false, port, error: e instanceof Error ? e.message : String(e) }
    } finally {
      if (mine === seq) checking.value = false
    }
  }

  function fix(port: number, allowPublic = false): Promise<void> {
    if (!backend) return Promise.resolve()
    if (running) return running                    // single flight: the second click shares the first run
    const run = async (): Promise<void> => {
      const mine = ++seq                            // answers of checks started before the fix are now stale
      fixing.value = true; result.value = null; failure.value = ''
      try {
        const out = await backend.fix(port, allowPublic)
        if (out.result === 'busy') return           // another window or call is already fixing; its result arrives via the next check
        if (out.result === 'unsupported') { result.value = 'unsupported'; return }
        if (mine === seq) report.value = out.report
        result.value = out.result
        if (out.result === 'failed') failure.value = out.message
      } catch (e) {
        result.value = 'failed'; failure.value = e instanceof Error ? e.message : String(e)
      } finally {
        fixing.value = false; running = null
      }
    }
    running = run()
    return running
  }

  const blocked = computed(() => report.value?.status === 'blocked')
  const publicNetwork = computed(() => report.value?.issues.includes('public_network') ?? false)
  /** Steps to show by hand: the user declined the prompt, the fix failed, or the platform has no automatic fix. */
  const manual = computed(() => result.value === 'declined' || result.value === 'failed' || result.value === 'unsupported' || report.value?.status === 'guidance'
    || (blocked.value && report.value?.can_fix === false))
  const reset = (): void => { report.value = null; result.value = null; failure.value = '' }

  return { enabled, report, checking, fixing, result, failure, dismissed, blocked, publicNetwork, manual, check, fix, reset, openNetworkSettings: () => backend?.openNetworkSettings() ?? Promise.resolve() }
}

export const lanFirewall = createLanFirewall(inDesktopShell() ? shellBackend : null)

/** The command a user can run by hand in an administrator terminal (Windows). Only digits reach the text. */
export const manualCommand = (port: number): string =>
  `netsh advfirewall firewall add rule name="Pisheyar (local network)" dir=in action=allow protocol=TCP localport=${Math.trunc(port)} profile=private,domain remoteip=localsubnet`
