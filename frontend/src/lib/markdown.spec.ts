import { describe, expect, it } from 'vitest'
import { renderMarkdown, toSeconds } from './markdown'

describe('renderMarkdown', () => {
  it('escapes model output so no markup can be injected', () => {
    const html = renderMarkdown('# <img src=x onerror=alert(1)>\n<script>alert(1)</script> "q"')
    expect(html).not.toContain('<img')
    expect(html).not.toContain('<script')
    expect(html).toContain('&lt;script&gt;')
  })
  it('renders headings, lists, quotes and emphasis', () => {
    const html = renderMarkdown('# Title\n> tldr\n- one **bold**\n- two *it*\n\ntext')
    expect(html).toContain('<h2>Title</h2>')
    expect(html).toContain('<blockquote>tldr</blockquote>')
    expect(html).toContain('<ul>\n<li>one <strong>bold</strong></li>\n<li>two <em>it</em></li>\n</ul>')
    expect(html).toContain('<p>text</p>')
  })
  it('turns timestamps into seek anchors with seconds', () => {
    const html = renderMarkdown('see [03:15] and [1:02:03]')
    expect(html).toContain('<a href="#" class="ts" data-t="195">03:15</a>')
    expect(html).toContain('data-t="3723"')
  })
  it('leaves out-of-range timestamps as plain text', () => {
    expect(renderMarkdown('[01:75]')).not.toContain('data-t')
    expect(toSeconds(undefined, '5', '61')).toBeNull()
  })
})
