export interface Token { text: string; word: string | null }

const WORD = /[A-Za-z][A-Za-z'’-]*[A-Za-z]|[A-Za-z]/g

/** Split an English line into plain text and clickable words (apostrophes and hyphens stay inside a word). */
export function tokenize(text: string): Token[] {
  const out: Token[] = []
  let last = 0
  for (const m of text.matchAll(WORD)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index), word: null })
    out.push({ text: m[0], word: m[0] })
    last = m.index + m[0].length
  }
  if (last < text.length) out.push({ text: text.slice(last), word: null })
  return out
}

/** Remove the bidi isolate marks used for display so stored sentences are plain text. */
export const plain = (s: string): string => s.replace(/[⁦⁩]/g, '')
