import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const patchVideo = vi.fn()
vi.mock('../api', () => ({ ApiError: class extends Error {}, api: { patchVideo: (...a: unknown[]) => patchVideo(...a) } }))
import VideoSharing from './VideoSharing.vue'
import { setLocale } from '../i18n'
import { toasts } from '../toasts'

beforeEach(() => { setLocale('en'); patchVideo.mockReset(); toasts.length = 0 })

describe('VideoSharing', () => {
  it('states the privacy rule and sends absolute values', async () => {
    patchVideo.mockResolvedValue({ id: 3, private: true, no_sync: false })
    const w = mount(VideoSharing, { props: { video: { id: 3, private: false, no_sync: false } } })
    expect(w.text()).toContain('private')
    await w.get('[data-testid=sw-private]').setValue(true); await flushPromises()
    expect(patchVideo).toHaveBeenCalledWith(3, { private: true }); expect(w.emitted('changed')).toHaveLength(1)
  })
  it('rolls the switch back and reports when saving fails', async () => {
    patchVideo.mockRejectedValue(new Error('boom'))
    const w = mount(VideoSharing, { props: { video: { id: 3, private: false, no_sync: false } } })
    await w.get('[data-testid=sw-nosync]').setValue(true); await flushPromises()
    expect((w.get('[data-testid=sw-nosync]').element as HTMLInputElement).checked).toBe(false); expect(toasts.length).toBe(1)
  })
})
