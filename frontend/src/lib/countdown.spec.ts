import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h } from 'vue'
import { useCountdown } from './countdown'

function mount(done: () => void) {
  let api!: ReturnType<typeof useCountdown>
  const app = createApp(defineComponent({ setup() { api = useCountdown(5, done); return () => h('div') } }))
  app.mount(document.createElement('div'))
  return { api, app }
}
beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers() })

describe('useCountdown', () => {
  it('counts down 5 seconds then fires once', () => {
    const done = vi.fn(); const { api } = mount(done)
    api.start()
    vi.advanceTimersByTime(4000); expect(api.left.value).toBe(1); expect(done).not.toHaveBeenCalled()
    vi.advanceTimersByTime(1000); expect(done).toHaveBeenCalledTimes(1); expect(api.left.value).toBeNull()
    vi.advanceTimersByTime(10000); expect(done).toHaveBeenCalledTimes(1)
  })
  it('cancel stops it and a restart begins again at 5', () => {
    const done = vi.fn(); const { api } = mount(done)
    api.start(); vi.advanceTimersByTime(2000); api.cancel()
    vi.advanceTimersByTime(10000); expect(done).not.toHaveBeenCalled()
    api.start(); api.start(); expect(api.left.value).toBe(5)
    vi.advanceTimersByTime(5000); expect(done).toHaveBeenCalledTimes(1)
  })
  it('unmounting drops a pending countdown', () => {
    const done = vi.fn(); const { api, app } = mount(done)
    api.start(); app.unmount(); vi.advanceTimersByTime(10000)
    expect(done).not.toHaveBeenCalled()
  })
})
