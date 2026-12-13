/**
 * Tiny, safe Markdown renderer for LLM output.
 * Everything is HTML-escaped FIRST; only tags produced here ever reach the DOM, so model output cannot inject markup.
 * Timestamps such as [03:15] or [1:02:03] become seek anchors carrying the second count in `data-t`.
 */
export function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
}

const TS = /\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\]/g

/** Seconds for a timestamp's parts, or null when minutes/seconds are out of range. */
export function toSeconds(h: string | undefined, m: string, s: string): number | null {
  const mm = Number(m); const ss = Number(s)
  if (ss > 59 || (h !== undefined && mm > 59)) return null
  return Number(h ?? 0) * 3600 + mm * 60 + ss
}

function inline(escaped: string): string {
  return escaped
    .replace(TS, (all, h: string | undefined, m: string, s: string) => {
      const sec = toSeconds(h, m, s)
      return sec === null ? all : `<a href="#" class="ts" data-t="${sec}">${all.slice(1, -1)}</a>`
    })
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>')
}

export function renderMarkdown(src: string): string {
  const out: string[] = []
  let list = false
  const close = () => { if (list) { out.push('</ul>'); list = false } }
  for (const raw of src.replace(/\r\n?/g, '\n').split('\n')) {
    const line = escapeHtml(raw.trimEnd())
    const h = /^(#{1,3})\s+(.*)$/.exec(line)
    const li = /^\s*[-*]\s+(.*)$/.exec(line)
    const bq = /^&gt;\s?(.*)$/.exec(line)
    if (h) { close(); out.push(`<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`) }  // h2..h4 under the page's h1
    else if (li) { if (!list) { out.push('<ul>'); list = true } out.push(`<li>${inline(li[1])}</li>`) }
    else if (bq) { close(); out.push(`<blockquote>${inline(bq[1])}</blockquote>`) }
    else if (!line.trim()) close()
    else { close(); out.push(`<p>${inline(line)}</p>`) }
  }
  close()
  return out.join('\n')
}
