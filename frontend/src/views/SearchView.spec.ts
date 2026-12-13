import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const search = vi.fn()
vi.mock('../api', () => ({ ApiError: class extends Error {}, api: { search: (...a: unknown[]) => search(...a) } }))
import SearchView from './SearchView.vue'

const R = (title: string) => ({ query: '', indexing: false, groups: [{ video_id: 1, title, has_thumb: false, total_hits: 1, hits: [{ lang: 'en', start: 9, segments: [{ text: 'a ', hit: false }, { text: 'hit', hit: true }] }] }] })
const stubs = { 'router-link': { template: '<a><slot /></a>' } }
beforeEach(() => { vi.useFakeTimers(); search.mockReset() })
afterEach(() => vi.useRealTimers())

describe('SearchView', () => {
  it('does not query for fewer than two characters', async () => {
    const w = mount(SearchView, { global: { stubs } })
    await w.find('input').setValue('a'); await vi.advanceTimersByTimeAsync(400)
    expect(search).not.toHaveBeenCalled()
  })
  it('renders highlighted segments with mark, never raw HTML', async () => {
    search.mockResolvedValue(R('<i>x</i>'))
    const w = mount(SearchView, { global: { stubs } })
    await w.find('input').setValue('hit'); await vi.advanceTimersByTimeAsync(400); await flushPromises()
    expect(w.find('mark').text()).toBe('hit')
    expect(w.find('strong').text()).toBe('<i>x</i>')
  })
  it('a late response of an older query never overwrites a newer one', async () => {
    let late: (v: unknown) => void = () => undefined
    search.mockImplementationOnce(() => new Promise((r) => { late = r }))
    search.mockResolvedValueOnce(R('newer'))
    const w = mount(SearchView, { global: { stubs } })
    await w.find('input').setValue('ab'); await vi.advanceTimersByTimeAsync(400)
    await w.find('input').setValue('abc'); await vi.advanceTimersByTimeAsync(400); await flushPromises()
    late(R('older')); await flushPromises()
    expect(w.find('strong').text()).toBe('newer')
  })
})
