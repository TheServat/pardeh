/** Which install flow the "Install browser extension" section shows. Pure, so every state is unit tested. */
export interface ExtBrowser { id: string; name: string; kind: 'chromium' | 'firefox'; extensions_page: string; store: boolean }
export interface ExtLink { connected: boolean; paired_at: number | null; last_seen: number | null; last_cookies_at: number | null }
export interface ExtInfo { path: string; found: boolean; desktop: boolean; xpi: boolean; link: ExtLink; browsers: ExtBrowser[] }

/**
 * store: open the browser's store page (one click). xpi: open the signed Firefox file. manual: developer-mode steps with
 * the real folder. missing: this build does not include the extension (only a source run or an old install).
 */
export type ExtMode = 'store' | 'xpi' | 'manual' | 'missing'

export function pickBrowser(info: ExtInfo, chosen: string): ExtBrowser | null {
  return info.browsers.find((b) => b.id === chosen) ?? info.browsers[0] ?? null
}

export function installMode(info: ExtInfo, browser: ExtBrowser | null): ExtMode {
  if (browser?.store) return 'store'
  if (!info.found) return 'missing'
  if (browser?.kind === 'firefox' && info.xpi) return 'xpi'
  return 'manual'
}

/** The page to copy for the manual flow; Chromium browsers share the steps, Firefox has its own page. */
export function copyTarget(browser: ExtBrowser | null): string {
  return browser?.extensions_page ?? 'chrome://extensions'
}

export type LinkState = 'none' | 'paired' | 'sent'
/** none: never connected; paired: connected, no cookies yet; sent: cookies were received. */
export function linkState(link: ExtLink): LinkState {
  return link.last_cookies_at ? 'sent' : link.connected ? 'paired' : 'none'
}
