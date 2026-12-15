import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { LibraryFolder, LibraryFolders } from '../types'

const libraryFolders = vi.fn(), saveLibraryFolders = vi.fn(), rescan = vi.fn(), openLibraryFolder = vi.fn()
vi.mock('../api', () => ({
  ApiError: class extends Error { constructor(public status: number, m = '') { super(m) } },
  api: { libraryFolders: (...a: unknown[]) => libraryFolders(...a), saveLibraryFolders: (...a: unknown[]) => saveLibraryFolders(...a), rescan: (...a: unknown[]) => rescan(...a), openLibraryFolder: (...a: unknown[]) => openLibraryFolder(...a) },
}))
import { setLocale } from '../i18n'
import FolderList from './FolderList.vue'
import { ApiError } from '../api'
import { folderErrorText, splitPath } from '../lib/folders'

const F = (path: string, over: Partial<LibraryFolder> = {}): LibraryFolder => ({ path, download: false, available: true, writable: true, free: 50e9, total: 100e9, error: '', ...over })
const L = (folders: LibraryFolder[], rev = 0): LibraryFolders => ({ rev, folders })
const base = (): LibraryFolders => L([F('D:\\Oly\\media', { download: true }), F('E:\\Movies'), F('F:\\Usb\\Clips', { available: false, free: null, total: null, error: 'missing' })])

beforeEach(() => { setLocale('en'); [libraryFolders, saveLibraryFolders, rescan, openLibraryFolder].forEach((f) => f.mockReset()); delete (window as { __TAURI__?: unknown }).__TAURI__ })
afterEach(() => { delete (window as { __TAURI__?: unknown }).__TAURI__ })

describe('FolderList', () => {
  it('shows every folder with the download badge, free space and the unavailable state', async () => {
    libraryFolders.mockResolvedValue(base())
    const w = mount(FolderList); await flushPromises()
    const rows = w.findAll('li')
    expect(rows).toHaveLength(3)
    expect(rows[0].find('[data-testid=badge-download]').exists()).toBe(true)
    expect(rows[1].get('[data-testid=folder-status]').text()).toContain('46.6 GB')
    expect(rows[2].get('[data-testid=folder-status]').text()).toBe('Not available')
    expect(rows[2].get('input[type=radio]').attributes('disabled')).toBeDefined()
    expect(rows[1].get('[data-testid=folder-path]').attributes('dir')).toBe('ltr')
    expect(rows[1].get('[data-testid=folder-path]').attributes('title')).toBe('E:\\Movies')
  })

  it('cannot remove the download folder', async () => {
    libraryFolders.mockResolvedValue(base())
    const w = mount(FolderList); await flushPromises()
    expect(w.findAll('[data-testid=folder-remove]')[0].attributes('disabled')).toBeDefined()
    expect(w.findAll('[data-testid=folder-remove]')[1].attributes('disabled')).toBeUndefined()
  })

  it('makes another folder the download folder with the revision it saw', async () => {
    libraryFolders.mockResolvedValue(base())
    const after = L([F('D:\\Oly\\media'), F('E:\\Movies', { download: true }), base().folders[2]], 1)
    saveLibraryFolders.mockResolvedValue(after)
    const w = mount(FolderList); await flushPromises()
    await w.findAll('[data-testid=folder-radio]')[1].setValue(true); await flushPromises()
    expect(saveLibraryFolders).toHaveBeenCalledWith({ folders: ['D:\\Oly\\media', 'E:\\Movies', 'F:\\Usb\\Clips'], download: 'E:\\Movies', rev: 0 })
    expect(w.emitted('changed')![1][0]).toEqual(after)
  })

  it('removes a scan folder', async () => {
    libraryFolders.mockResolvedValue(base())
    saveLibraryFolders.mockResolvedValue(L([base().folders[0], base().folders[1]], 1))
    const w = mount(FolderList); await flushPromises()
    await w.findAll('[data-testid=folder-remove]')[2].trigger('click'); await flushPromises()
    expect(saveLibraryFolders.mock.calls[0][0].folders).toEqual(['D:\\Oly\\media', 'E:\\Movies'])
    expect(w.findAll('li')).toHaveLength(2)
  })

  it('adds several folders from the native dialog in one save, skipping duplicates', async () => {
    const invoke = vi.fn().mockResolvedValue(['G:\\New', 'e:\\movies\\'])
    ;(window as { __TAURI__?: unknown }).__TAURI__ = { core: { invoke } }
    libraryFolders.mockResolvedValue(base())
    saveLibraryFolders.mockResolvedValue(L([...base().folders, F('G:\\New')], 1))
    const w = mount(FolderList); await flushPromises()
    await w.get('[data-testid=folder-add]').trigger('click'); await flushPromises()
    expect(invoke).toHaveBeenCalledWith('plugin:dialog|open', { options: { directory: true, multiple: true, title: 'Choose library folders' } })
    expect(saveLibraryFolders.mock.calls[0][0].folders).toEqual(['D:\\Oly\\media', 'E:\\Movies', 'F:\\Usb\\Clips', 'G:\\New'])
  })

  it('falls back to a text input without the desktop shell', async () => {
    libraryFolders.mockResolvedValue(base())
    saveLibraryFolders.mockResolvedValue(L([...base().folders, F('G:\\Typed')], 1))
    const w = mount(FolderList); await flushPromises()
    expect(w.find('[data-testid=folder-input]').exists()).toBe(false)
    await w.get('[data-testid=folder-add]').trigger('click'); await flushPromises()
    await w.get('[data-testid=folder-input]').setValue('  G:\\Typed ')
    await w.get('[data-testid=folder-input-add]').trigger('click'); await flushPromises()
    expect(saveLibraryFolders.mock.calls[0][0].folders.at(-1)).toBe('G:\\Typed')
    expect(w.find('[data-testid=folder-input]').exists()).toBe(false)
  })

  it('shows the server validation error in the chosen language and keeps the list', async () => {
    libraryFolders.mockResolvedValue(base())
    saveLibraryFolders.mockRejectedValue(new ApiError(422, 'folder_missing:G:\\Nope'))
    const w = mount(FolderList); await flushPromises()
    await w.get('[data-testid=folder-add]').trigger('click'); await flushPromises()
    await w.get('[data-testid=folder-input]').setValue('G:\\Nope')
    await w.get('[data-testid=folder-input-add]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid=folder-note]').text()).toContain('This folder does not exist')
    expect(w.findAll('li')).toHaveLength(3)
  })

  it('reloads the list when another save won (409)', async () => {
    libraryFolders.mockResolvedValueOnce(base()).mockResolvedValueOnce(L([base().folders[0]], 5))
    saveLibraryFolders.mockRejectedValue(new ApiError(409, 'folders_changed'))
    const w = mount(FolderList); await flushPromises()
    await w.findAll('[data-testid=folder-remove]')[1].trigger('click'); await flushPromises()
    expect(w.findAll('li')).toHaveLength(1)
    expect(w.get('[data-testid=folder-note]').text()).toContain('changed elsewhere')
  })

  it('queues quick saves one after another, each from the newest list', async () => {
    libraryFolders.mockResolvedValue(base())
    let release!: (v: LibraryFolders) => void
    saveLibraryFolders.mockImplementationOnce(() => new Promise((r) => { release = r }))
    const w = mount(FolderList); await flushPromises()
    const first = (w.vm as unknown as { $: { setupState: { addPaths: (p: string[]) => Promise<boolean> } } }).$.setupState.addPaths
    const a = first(['G:\\One']); const b = first(['H:\\Two'])
    await flushPromises()
    expect(saveLibraryFolders).toHaveBeenCalledTimes(1)  // the second waits for the first
    saveLibraryFolders.mockResolvedValueOnce(L([...base().folders, F('G:\\One'), F('H:\\Two')], 2))
    release(L([...base().folders, F('G:\\One')], 1))
    await Promise.all([a, b]); await flushPromises()
    expect(saveLibraryFolders.mock.calls[1][0]).toMatchObject({ rev: 1 })
    expect(saveLibraryFolders.mock.calls[1][0].folders.slice(-2)).toEqual(['G:\\One', 'H:\\Two'])
  })

  it('rescans and reports added items and skipped folders', async () => {
    libraryFolders.mockResolvedValue(base())
    rescan.mockResolvedValue({ videos: 3, subtitles: 2, skipped: 0, truncated: false, unavailable: [{ path: 'F:\\Usb\\Clips', error: 'missing' }] })
    const w = mount(FolderList); await flushPromises()
    await w.get('[data-testid=folder-rescan]').trigger('click'); await flushPromises()
    const r = w.get('[data-testid=folder-scan]').text()
    expect(r).toContain('Added 3 videos and 2 subtitle tracks') ; expect(r).toContain('F:\\Usb\\Clips')
  })

  it('shows a retryable error when the list cannot be loaded', async () => {
    libraryFolders.mockRejectedValueOnce(new ApiError(500, 'boom')).mockResolvedValueOnce(base())
    const w = mount(FolderList); await flushPromises()
    expect(w.get('[role=alert]').text()).toBeTruthy()
    await w.get('[role=alert] button').trigger('click'); await flushPromises()
    expect(w.findAll('li')).toHaveLength(3)
  })
})

describe('folder helpers', () => {
  it('splits a path so the last segment stays visible', () => {
    expect(splitPath('D:\\Videos\\Movies\\2024')).toEqual({ head: 'D:\\Videos\\Movies', tail: '\\2024' })
    expect(splitPath('/home/me/Videos/')).toEqual({ head: '/home/me', tail: '/Videos' })
    expect(splitPath('C:')).toEqual({ head: '', tail: 'C:' })
  })
  it('maps codes to texts and keeps unknown messages', () => {
    expect(folderErrorText('folder_nested:E:\\a')).toContain('inside another')
    expect(folderErrorText('weird thing')).toBe('weird thing')
  })
  it('has no nested form and Enter in the path box adds the path without submitting an outer form', async () => {
    libraryFolders.mockResolvedValue(base()); saveLibraryFolders.mockResolvedValue(L([...base().folders, F('G:\\Typed')], 1))
    const outer = vi.fn((e: Event) => e.preventDefault())
    const host = document.createElement('form'); host.addEventListener('submit', outer); document.body.appendChild(host)
    const w = mount(FolderList, { attachTo: host }); await flushPromises()
    window.__TAURI__ = undefined
    await w.get('[data-testid=folder-add]').trigger('click'); await flushPromises()
    expect(w.find('form').exists()).toBe(false)
    await w.get('[data-testid=folder-input]').setValue('G:\\Typed')
    await w.get('[data-testid=folder-input]').trigger('keydown', { key: 'Enter' }); await flushPromises()
    expect(saveLibraryFolders).toHaveBeenCalledTimes(1); expect(outer).not.toHaveBeenCalled()
    w.unmount(); host.remove()
  })
  it('puts the radio back on the real download folder when the save fails', async () => {
    libraryFolders.mockResolvedValue(base()); saveLibraryFolders.mockRejectedValue(new ApiError(500, 'boom'))
    const w = mount(FolderList, { attachTo: document.body }); await flushPromises()
    const radios = w.findAll('[data-testid=folder-radio]')
    await radios[1].setValue(true); await flushPromises()
    expect((radios[0].element as HTMLInputElement).checked).toBe(true)
    expect((radios[1].element as HTMLInputElement).checked).toBe(false)
    w.unmount()
  })
})
