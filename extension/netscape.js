// Convert browser cookie objects to the Netscape cookies.txt format used by yt-dlp.
export function toNetscape(cookies) {
  const lines = ['# Netscape HTTP Cookie File']
  for (const c of cookies) {
    const domain = (c.httpOnly ? '#HttpOnly_' : '') + c.domain
    const expiry = c.expirationDate ? Math.floor(c.expirationDate) : 0
    const clean = (s) => String(s).replace(/[\t\r\n]/g, '')
    lines.push([domain, c.domain.startsWith('.') ? 'TRUE' : 'FALSE', c.path || '/', c.secure ? 'TRUE' : 'FALSE', expiry, clean(c.name), clean(c.value)].join('\t'))
  }
  return lines.join('\n') + '\n'
}
