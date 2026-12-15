import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const licenses = vi.fn()
vi.mock('../api', () => ({ api: { licenses: (...a: unknown[]) => licenses(...a) } }))
import LicensesCard from './LicensesCard.vue'

const INFO = { license: 'GPL-3.0-or-later', copyright: 'c', source: 'https://github.com/TheServat/pardeh', license_url: 'https://www.gnu.org/licenses/gpl-3.0.html', notices: '| vue | 3 | MIT |' }
beforeEach(() => licenses.mockReset())

describe('LicensesCard', () => {
  it('loads the notices once, only when opened', async () => {
    licenses.mockResolvedValue(INFO)
    const w = mount(LicensesCard)
    expect(licenses).not.toHaveBeenCalled()
    await w.get('[data-testid=licenses-toggle]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid=licenses-text]').text()).toContain('| vue | 3 | MIT |')
    await w.get('[data-testid=licenses-toggle]').trigger('click')  // hide
    await w.get('[data-testid=licenses-toggle]').trigger('click')  // show again: no second request
    expect(licenses).toHaveBeenCalledTimes(1)
  })
  it('shows an inline error and allows a retry when loading fails', async () => {
    licenses.mockRejectedValueOnce(new Error('x')).mockResolvedValue(INFO)
    const w = mount(LicensesCard)
    await w.get('[data-testid=licenses-toggle]').trigger('click'); await flushPromises()
    expect(w.find('[data-testid=licenses-failed]').exists()).toBe(true)
    await w.get('[data-testid=licenses-toggle]').trigger('click'); await w.get('[data-testid=licenses-toggle]').trigger('click'); await flushPromises()
    expect(w.find('[data-testid=licenses-text]').exists()).toBe(true)
  })
  it('only links http(s) sources', async () => {
    licenses.mockResolvedValue({ ...INFO, source: 'javascript:alert(1)' })
    const w = mount(LicensesCard)
    await w.get('[data-testid=licenses-toggle]').trigger('click'); await flushPromises()
    expect(w.html()).not.toContain('javascript:')
  })
})
