import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { iconNames, ICONS, MIRRORED } from '../lib/icons'
import { placeMenu, stepIndex, typeahead, type MenuItem } from '../lib/menu'
import Button from './Button.vue'
import Icon from './Icon.vue'
import Menu from './Menu.vue'

const tick = () => new Promise((r) => setTimeout(r, 20))

describe('Icon', () => {
  it('renders an accessible 24px-grid svg with the shared stroke style', () => {
    const w = mount(Icon, { props: { name: 'play', size: 30 } })
    const svg = w.find('svg')
    expect(svg.attributes()).toMatchObject({ viewBox: '0 0 24 24', 'stroke-width': '1.75', 'stroke-linecap': 'round', width: '30', 'aria-hidden': 'true' })
    expect(svg.html()).toContain('<path')
    expect(mount(Icon, { props: { name: 'play', title: 'Play' } }).find('svg').attributes('role')).toBe('img')
  })
  it('rejects unknown names at the type level and renders nothing at run time', () => {
    // @ts-expect-error 'nope' is not an IconName
    const w = mount(Icon, { props: { name: 'nope' } })
    expect(w.find('svg').element.innerHTML).toBe('')
  })
  it('covers the app actions and only mirrors direction-bearing icons', () => {
    for (const n of ['play', 'pause', 'download', 'subtitles', 'translate', 'summary', 'search', 'bookmark', 'vocabulary', 'settings', 'delete', 'edit', 'more', 'close', 'refresh', 'link', 'upload', 'folder', 'playlist', 'tag', 'cookies'])
      expect(iconNames).toContain(n)
    expect(Object.values(ICONS).every((p) => p.length > 5)).toBe(true)
    expect(MIRRORED.has('chevron-right')).toBe(true); expect(MIRRORED.has('delete')).toBe(false)
    expect(MIRRORED.has('play')).toBe(false); expect(MIRRORED.has('skip-next')).toBe(false)  // transport icons never mirror
    expect(mount(Icon, { props: { name: 'chevron-right' } }).find('svg').classes()).toContain('mirror')
    expect(mount(Icon, { props: { name: 'play' } }).find('svg').classes()).not.toContain('mirror')
  })
})

describe('Button', () => {
  it('applies variant and size classes and puts the icon before the label', () => {
    const w = mount(Button, { props: { variant: 'primary', size: 'sm', icon: 'download' }, slots: { default: 'Get' } })
    expect(w.classes()).toEqual(expect.arrayContaining(['btn', 'btn-primary', 'btn-sm']))
    expect(w.element.firstElementChild?.tagName.toLowerCase()).toBe('svg')
    expect(w.text()).toBe('Get')
  })
  it('icon-only round buttons expose label as aria-label and tooltip', () => {
    const w = mount(Button, { props: { round: true, icon: 'close', label: 'Close' } })
    expect(w.attributes('aria-label')).toBe('Close'); expect(w.attributes('title')).toBe('Close')
    expect(w.classes()).toContain('btn-round')
  })
  it('emits click, but not when disabled or loading', async () => {
    const w = mount(Button, { slots: { default: 'Go' } })
    await w.trigger('click'); expect(w.emitted('click')).toHaveLength(1)
    await w.setProps({ loading: true })
    expect(w.attributes('aria-busy')).toBe('true'); expect(w.attributes('disabled')).toBeDefined(); expect(w.find('.btn-spin').exists()).toBe(true)
    await w.trigger('click'); expect(w.emitted('click')).toHaveLength(1)
    await w.setProps({ loading: false, disabled: true })
    await w.trigger('click'); expect(w.emitted('click')).toHaveLength(1)
  })
  it('is a real submit/button element and reports pressed state', () => {
    const w = mount(Button, { props: { type: 'submit', pressed: true } })
    expect(w.attributes('type')).toBe('submit'); expect(w.attributes('aria-pressed')).toBe('true')
  })
})

describe('menu geometry', () => {
  const view = { width: 800, height: 600 }
  const size = { width: 200, height: 150 }
  it('aligns to the inline start, flips at edges and stays inside the viewport', () => {
    expect(placeMenu({ left: 100, right: 130, top: 100, bottom: 130 }, size, view, false)).toMatchObject({ left: 100, top: 136, above: false })
    expect(placeMenu({ left: 600, right: 790, top: 100, bottom: 130 }, size, view, false).left).toBe(590)
    expect(placeMenu({ left: 100, right: 130, top: 100, bottom: 130 }, size, view, true).left).toBe(100)  // would overflow to the left: flips
    expect(placeMenu({ left: 0, right: 20, top: 100, bottom: 130 }, size, view, true).left).toBe(8)
    expect(placeMenu({ left: 100, right: 300, top: 100, bottom: 130 }, size, view, true).left).toBe(100)
    const low = placeMenu({ left: 100, right: 130, top: 540, bottom: 570 }, size, view, false)
    expect(low.above).toBe(true); expect(low.top).toBe(384)
  })
  it('steps over disabled items and types ahead', () => {
    const items = [{ label: 'Open' }, { label: 'Delete', disabled: true }, { label: 'Download' }]
    expect(stepIndex(items, 0, 1)).toBe(2); expect(stepIndex(items, 0, -1)).toBe(2); expect(stepIndex([{ disabled: true }], 0, 1)).toBe(-1)
    expect(typeahead(items, 'd', 0)).toBe(2); expect(typeahead(items, 'de', 0)).toBe(-1); expect(typeahead(items, 'o', 2)).toBe(0)
  })
})

describe('Menu', () => {
  const items: MenuItem[] = [
    { id: 'open', label: 'Open', icon: 'play' },
    { id: 'off', label: 'Hidden', disabled: true },
    { id: 'sub', label: 'Playlists', children: [{ id: 'pl:1', label: 'Alpha' }, { id: 'pl:2', label: 'Beta' }] },
    { id: 'del', label: 'Delete', danger: true, confirm: true, confirmLabel: 'Really?' },
  ]
  const mk = () => mount(Menu, { props: { items, label: 'More' }, attachTo: document.body })
  const panel = () => document.body.querySelector('[role=menu]') as HTMLElement | null
  const rows = () => [...document.body.querySelectorAll<HTMLElement>('[role=menuitem]')]
  const key = (k: string) => (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }))
  afterEach(() => { document.body.innerHTML = '' })

  it('opens from the trigger with proper aria and focuses the first item', async () => {
    const w = mk()
    const btn = w.find('button')
    expect(btn.attributes('aria-haspopup')).toBe('menu'); expect(btn.attributes('aria-expanded')).toBe('false')
    await btn.trigger('click'); await tick()
    expect(panel()).not.toBeNull(); expect(btn.attributes('aria-expanded')).toBe('true')
    expect(document.activeElement).toBe(rows()[0])
    w.unmount()
  })
  it('moves with arrows (skipping disabled), Home/End and typeahead, Esc closes and refocuses the trigger', async () => {
    const w = mk()
    await w.find('button').trigger('click'); await tick()
    key('ArrowDown'); await tick(); expect(document.activeElement?.getAttribute('data-id')).toBe('sub')
    key('End'); await tick(); expect(document.activeElement?.getAttribute('data-id')).toBe('del')
    key('Home'); await tick(); expect(document.activeElement?.getAttribute('data-id')).toBe('open')
    key('d'); await tick(); expect(document.activeElement?.getAttribute('data-id')).toBe('del')
    key('Escape'); await tick()
    expect(panel()).toBeNull(); expect(document.activeElement).toBe(w.find('button').element)
    w.unmount()
  })
  it('selects with Enter and closes; disabled items do nothing', async () => {
    const w = mk()
    await w.find('button').trigger('click'); await tick()
    rows()[1].click(); await tick()
    expect(w.emitted('select')).toBeUndefined(); expect(panel()).not.toBeNull()
    rows()[0].click(); await tick()
    expect(w.emitted('select')![0]).toEqual(['open']); expect(panel()).toBeNull()
    w.unmount()
  })
  it('closes on a click outside but not inside', async () => {
    const w = mk()
    await w.find('button').trigger('click'); await tick()
    panel()!.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); await tick()
    expect(panel()).not.toBeNull()
    document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); await tick()
    expect(panel()).toBeNull()
    w.unmount()
  })
  it('destructive items need a second activation; Esc cancels the first', async () => {
    const w = mk()
    await w.find('button').trigger('click'); await tick()
    rows()[3].click(); await tick()
    expect(w.emitted('select')).toBeUndefined(); expect(rows()[3].textContent).toContain('Really?')
    key('Escape'); await tick()
    expect(panel()).not.toBeNull(); expect(rows()[3].textContent).toContain('Delete')
    rows()[3].click(); await tick(); rows()[3].click(); await tick()
    expect(w.emitted('select')![0]).toEqual(['del'])
    w.unmount()
  })
  it('opens a sub-list and goes back with Esc', async () => {
    const w = mk()
    await w.find('button').trigger('click'); await tick()
    rows()[2].click(); await tick()
    expect(rows().map((r) => r.getAttribute('data-id'))).toEqual(['__back', 'pl:1', 'pl:2'])
    key('Escape'); await tick()
    expect(rows().map((r) => r.getAttribute('data-id'))).toContain('sub')
    rows()[2].click(); await tick(); rows()[2].click(); await tick()
    expect(w.emitted('select')![0]).toEqual(['pl:2'])
    w.unmount()
  })
  it('opens with ArrowDown on the trigger', async () => {
    const w = mk()
    await w.find('button').trigger('keydown', { key: 'ArrowDown' }); await tick()
    expect(panel()).not.toBeNull()
    w.unmount()
  })
})
