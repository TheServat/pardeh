import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { CommunityInfo, CommunityRevision } from '../types'

const community = vi.fn(), applyCommunity = vi.fn()
vi.mock('../api', () => ({ ApiError: class extends Error {}, api: { community: (...a: unknown[]) => community(...a), applyCommunity: (...a: unknown[]) => applyCommunity(...a) } }))
import CommunitySubtitles from './CommunitySubtitles.vue'
import { setLocale } from '../i18n'

const R = (over: Partial<CommunityRevision> = {}): CommunityRevision => ({
  id: 1, parent_id: null, author: 'Ali', stars_average: 4.5, stars_count: 12, score: 0.5, is_default: false, size: 2048, meta: { model: 'gemini-2.5', provider: 'gemini' }, created_at: null, ...over,
})
const info = (over: Partial<CommunityInfo> = {}): CommunityInfo => ({
  available: true, reason: null,
  tracks: { fa: { revisions: [R({ id: 1, score: 0.9 }), R({ id: 2, is_default: true, author: null }), R({ id: 3, score: 0.1 })], selected_revision_id: null, has_local: false } }, ...over,
})
beforeEach(() => { setLocale('en'); community.mockReset(); applyCommunity.mockReset() })

describe('CommunitySubtitles', () => {
  it('stays hidden when nothing is available', async () => {
    community.mockResolvedValue({ available: false, reason: 'none', tracks: {} })
    const w = mount(CommunitySubtitles, { props: { videoId: 7 } }); await flushPromises()
    expect(w.find('[data-testid=community]').exists()).toBe(false)
  })
  it('opens by itself for a missing language, lists the default first and preselects it', async () => {
    community.mockResolvedValue(info())
    const w = mount(CommunitySubtitles, { props: { videoId: 7 } }); await flushPromises()
    const radios = w.findAll('input[type=radio]')
    expect(radios.map((r) => (r.element as HTMLInputElement).value)).toEqual(['2', '1', '3'])
    expect((radios[0].element as HTMLInputElement).checked).toBe(true)
    expect(w.find('[data-testid=badge-default]').exists()).toBe(true)
    expect(w.text()).toContain('Anonymous'); expect(w.text()).toContain('gemini-2.5 (gemini)')
  })
  it('applies the chosen revision once, emits and reloads', async () => {
    community.mockResolvedValue(info()); applyCommunity.mockResolvedValue({ lang: 'fa', revision_id: 3 })
    const w = mount(CommunitySubtitles, { props: { videoId: 7 } }); await flushPromises()
    await w.get('[data-testid=rev-3]').setValue(true)
    await w.get('[data-testid=use-fa]').trigger('click'); await w.get('[data-testid=use-fa]').trigger('click')
    await flushPromises()
    expect(applyCommunity).toHaveBeenCalledTimes(1); expect(applyCommunity).toHaveBeenCalledWith(7, 'fa', 3)
    expect(w.emitted('applied')?.[0]).toEqual(['fa']); expect(community).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid=com-done]').exists()).toBe(true)
  })
  it('shows an inline error when applying fails', async () => {
    community.mockResolvedValue(info()); applyCommunity.mockRejectedValue(new Error('x'))
    const w = mount(CommunitySubtitles, { props: { videoId: 7 } }); await flushPromises()
    await w.get('[data-testid=use-fa]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid=com-error]').text()).toMatch(/Could not/)
  })
  it('is collapsed behind a button when every language exists locally', async () => {
    const i = info(); i.tracks.fa!.has_local = true; i.tracks.fa!.selected_revision_id = 1
    community.mockResolvedValue(i)
    const w = mount(CommunitySubtitles, { props: { videoId: 7 } }); await flushPromises()
    expect(w.find('input[type=radio]').exists()).toBe(false)
    await w.get('[data-testid=com-toggle]').trigger('click')
    expect(w.find('[data-testid=badge-using]').exists()).toBe(true)
  })
  it('drops the answer of a previous video', async () => {
    let first!: (v: CommunityInfo) => void
    community.mockImplementationOnce(() => new Promise((r) => { first = r })).mockResolvedValueOnce({ available: false, reason: 'none', tracks: {} })
    const w = mount(CommunitySubtitles, { props: { videoId: 1 } })
    await w.setProps({ videoId: 2 }); await flushPromises()
    first(info()); await flushPromises()
    expect(w.find('[data-testid=community]').exists()).toBe(false)
  })
  it('says nothing about an apply that finished after the video changed', async () => {
    community.mockResolvedValue(info())
    let done!: () => void
    applyCommunity.mockReturnValue(new Promise<void>((r) => { done = r }))
    const w = mount(CommunitySubtitles, { props: { videoId: 7 } }); await flushPromises()
    await w.get('[data-testid=use-fa]').trigger('click')
    await w.setProps({ videoId: 8 }); await flushPromises()
    done(); await flushPromises()
    expect(w.emitted('applied')).toBeUndefined(); expect(w.find('[data-testid=com-done]').exists()).toBe(false)
  })
})
