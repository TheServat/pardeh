import { describe, expect, it } from 'vitest'
import { copyTarget, installMode, linkState, pickBrowser, type ExtBrowser, type ExtInfo } from './browserExt'

const chrome: ExtBrowser = { id: 'chrome', name: 'Chrome', kind: 'chromium', extensions_page: 'chrome://extensions', store: false }
const edge: ExtBrowser = { id: 'edge', name: 'Edge', kind: 'chromium', extensions_page: 'edge://extensions', store: false }
const firefox: ExtBrowser = { id: 'firefox', name: 'Firefox', kind: 'firefox', extensions_page: 'about:debugging#/runtime/this-firefox', store: false }
const link = { connected: false, paired_at: null, last_seen: null, last_cookies_at: null }
const info = (o: Partial<ExtInfo> = {}): ExtInfo => ({ path: 'C:\\Oly\\extension', found: true, desktop: true, xpi: false, link, browsers: [chrome, edge, firefox], ...o })

describe('install mode', () => {
  it('uses the store when one is configured for the browser: one click', () => {
    expect(installMode(info(), { ...edge, store: true })).toBe('store')
  })
  it('opens the signed file in Firefox only when it was shipped', () => {
    expect(installMode(info({ xpi: true }), firefox)).toBe('xpi')
    expect(installMode(info({ xpi: false }), firefox)).toBe('manual')
    expect(installMode(info({ xpi: true }), chrome)).toBe('manual')  // the xpi is for Firefox only
  })
  it('guides Chromium browsers through the developer-mode steps', () => {
    expect(installMode(info(), chrome)).toBe('manual')
    expect(installMode(info(), null)).toBe('manual')  // no browser detected: still shows the folder and steps
  })
  it('says so when the build ships no extension, but a store page still works', () => {
    expect(installMode(info({ found: false }), chrome)).toBe('missing')
    expect(installMode(info({ found: false }), { ...chrome, store: true })).toBe('store')
  })
})

describe('browser choice and copy target', () => {
  it('falls back to the first detected browser for an unknown or empty choice', () => {
    expect(pickBrowser(info(), 'edge')).toBe(edge)
    expect(pickBrowser(info(), '')).toBe(chrome)
    expect(pickBrowser(info(), 'opera')).toBe(chrome)
    expect(pickBrowser(info({ browsers: [] }), 'edge')).toBeNull()
  })
  it('copies the right extensions address per browser', () => {
    expect(copyTarget(edge)).toBe('edge://extensions')
    expect(copyTarget(firefox)).toContain('about:debugging')
    expect(copyTarget(null)).toBe('chrome://extensions')
  })
})

describe('connection state', () => {
  it('tells never connected, connected and cookies received apart', () => {
    expect(linkState(link)).toBe('none')
    expect(linkState({ ...link, connected: true, paired_at: 5 })).toBe('paired')
    expect(linkState({ connected: true, paired_at: 5, last_seen: 9, last_cookies_at: 9 })).toBe('sent')
  })
})
