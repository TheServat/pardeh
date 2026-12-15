import { RouterLinkStub, config, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { bgOn } from '../lib/motion'
import BrandLoader from './BrandLoader.vue'
import JobPipeline from './JobPipeline.vue'
import WordField from './WordField.vue'
import WordPopover from './WordPopover.vue'

config.global.stubs = { ...config.global.stubs, RouterLink: RouterLinkStub }  // links render without a router

describe('JobPipeline', () => {
  it('lights the stage of the job and marks earlier ones done', () => {
    const w = mount(JobPipeline, { props: { kind: 'transcribe', status: 'running', progress: 0.4 } })
    const li = w.findAll('li')
    expect(li.map((x) => x.classes()[0])).toEqual(['done', 'now', 'next'])
    expect(li[1].attributes('aria-current')).toBe('step')
    expect(li[1].find('.pipe-link b').attributes('style')).toContain('--f: 0.4')
  })
  it('renders nothing for jobs outside the pipeline', () => {
    expect(mount(JobPipeline, { props: { kind: 'summarize', status: 'running', progress: 0.1 } }).find('.pipe').exists()).toBe(false)
  })
  it('finished last stage shows all stages done', () => {
    const w = mount(JobPipeline, { props: { kind: 'translate', status: 'done', progress: 1 } })
    expect(w.findAll('li').every((x) => x.classes().includes('done'))).toBe(true)
  })
})

describe('background setting', () => {
  beforeEach(() => { bgOn.value = true; localStorage.clear() })
  it('hides the word field when switched off and remembers the choice', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    const w = mount(WordField)
    expect(w.find('canvas').attributes('style') ?? '').not.toContain('display: none')
    bgOn.value = false
    await nextTick()
    expect(w.find('canvas').attributes('style')).toContain('display: none')
    await nextTick()
    expect(localStorage.getItem('oly.bg')).toBe('0')
    w.unmount()
  })
})

describe('BrandLoader', () => {
  it('announces itself politely with a label', () => {
    const w = mount(BrandLoader, { props: { label: 'Getting ready' } })
    expect(w.attributes('role')).toBe('status')
    expect(w.text()).toContain('Getting ready')
  })
})

describe('WordPopover extension slots', () => {
  it('renders the actions and meta slots for other features', () => {
    const pick = { word: 'year', sentence: 's', sentenceFa: '', time: 1, x: 100, y: 400 }
    const w = mount(WordPopover, {
      props: { pick, state: 'ready', meaning: 'سال', saved: false, saving: false }, global: { stubs: { teleport: true } },
      slots: { actions: '<button data-testid="speak">speak</button>', meta: '<p data-testid="ipa">/jɪə/</p>' },
    })
    expect(w.find('[data-testid=speak]').exists()).toBe(true)
    expect(w.find('[data-testid=ipa]').exists()).toBe(true)
    expect(w.find('.word-pop').classes()).toContain('above')  // room above the word: the card sits over it
  })
})
