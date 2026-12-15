import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const openUrl = vi.fn()
vi.mock('../api', () => ({ ApiError: class extends Error {}, api: { openUrl: (...a: unknown[]) => openUrl(...a) } }))
import { onExternalClick, openExternalUrl } from './safeUrl'

const click = (): MouseEvent => ({ preventDefault: vi.fn() } as unknown as MouseEvent)
beforeEach(() => { openUrl.mockReset(); openUrl.mockResolvedValue(undefined) })
afterEach(() => { delete (window as { __TAURI__?: unknown }).__TAURI__; vi.restoreAllMocks() })

describe('external links', () => {
  it('lets the browser follow the link outside the desktop shell', () => {
    const e = click(); onExternalClick(e, 'https://huggingface.co/x')
    expect(e.preventDefault).not.toHaveBeenCalled(); expect(openUrl).not.toHaveBeenCalled()
  })
  it('hands the click to the engine in the desktop shell', () => {
    window.__TAURI__ = { core: { invoke: vi.fn() } }
    const e = click(); onExternalClick(e, 'https://huggingface.co/x')
    expect(e.preventDefault).toHaveBeenCalled(); expect(openUrl).toHaveBeenCalledWith('https://huggingface.co/x')
  })
  it('never forwards a non-http(s) URL', () => {
    window.__TAURI__ = { core: { invoke: vi.fn() } }
    const e = click(); onExternalClick(e, 'javascript:alert(1)')
    expect(openUrl).not.toHaveBeenCalled()
  })
  it('opens a window in a plain browser', () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    openExternalUrl('https://github.com/x'); expect(open).toHaveBeenCalledWith('https://github.com/x', '_blank', 'noopener,noreferrer')
  })
})
