import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BarChart from './BarChart.vue'

describe('BarChart', () => {
  it('is a labelled image with every value in a table for screen readers', () => {
    const w = mount(BarChart, { props: { title: 'Per day', labels: ['a', 'b', 'c'], values: [1, 0, 3], valueLabel: 'Minutes', dayLabel: 'Day', format: (v: number) => `${v} min` } })
    const svg = w.find('svg')
    expect(svg.attributes('role')).toBe('img')
    expect(w.find(`#${svg.attributes('aria-labelledby')}`).text()).toBe('Per day')
    expect(w.findAll('tbody tr').map((r) => r.text())).toEqual(['a1 min', 'b0 min', 'c3 min'])
    expect(w.findAll('rect')).toHaveLength(3)
  })
})
