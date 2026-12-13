import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import CommandPalette from './CommandPalette.vue'

const push = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))

describe('CommandPalette', () => {
  it('opens with Ctrl+K, finds videos, playlists and commands, and navigates on Enter', async () => {
    vi.spyOn(api, 'videos').mockResolvedValue([{ id: 5, title: 'Python basics' }] as never)
    vi.spyOn(api, 'playlists').mockResolvedValue([{ id: 2, name: 'Python course', count: 3 }] as never)
    const w = mount(CommandPalette, { props: { open: false, 'onUpdate:open': (v: boolean) => w.setProps({ open: v }) }, attachTo: document.body })
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
    await flushPromises()
    expect(w.find('[data-testid=palette]').exists()).toBe(true)
    await w.find('input').setValue('python')
    await new Promise((r) => setTimeout(r, 300))
    await flushPromises()
    const labels = w.findAll('li[role=option]').map((l) => l.text())
    expect(labels.some((l) => l.includes('Python course'))).toBe(true)
    expect(labels.some((l) => l.includes('Python basics'))).toBe(true)
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
    await flushPromises()
    expect(push).toHaveBeenCalledWith('/playlists/2')
    expect(w.find('[data-testid=palette]').exists()).toBe(false)
    w.unmount()
  })
})
