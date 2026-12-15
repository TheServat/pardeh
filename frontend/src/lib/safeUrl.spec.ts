import { describe, expect, it } from 'vitest'
import { safeHttpUrl } from './safeUrl'

describe('safeHttpUrl', () => {
  it('accepts http and https', () => {
    expect(safeHttpUrl('https://www.youtube.com/watch?v=abc')).toBe('https://www.youtube.com/watch?v=abc')
    expect(safeHttpUrl('http://example.com/')).toBe('http://example.com/')
  })
  it.each(['javascript:alert(1)', ' javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,<script>1</script>', 'file:///etc/passwd', 'vbscript:x', 'ftp://x/y', '//evil.example/x', 'not a url', '', null, undefined])(
    'refuses %s', (u) => expect(safeHttpUrl(u as string)).toBeNull())
})
