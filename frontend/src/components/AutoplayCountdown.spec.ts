import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import AutoplayCountdown from './AutoplayCountdown.vue'

describe('AutoplayCountdown', () => {
  it('cancels on Esc, on an overlay click and plays now on the button', async () => {
    const w = mount(AutoplayCountdown, { props: { title: 'Next one', left: 4 }, attachTo: document.body })
    expect(w.text()).toContain('Next one')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await w.find('[data-testid=autoplay]').trigger('click')
    expect(w.emitted('cancel')).toHaveLength(2)
    await w.find('[data-testid=autoplay-now]').trigger('click')
    expect(w.emitted('now')).toHaveLength(1)
    expect(w.emitted('cancel')).toHaveLength(2)  // the inner box does not bubble a cancel
    w.unmount()
  })
})
