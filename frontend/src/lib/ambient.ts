/** Average colour of RGBA pixel data as an `r, g, b` triple (empty data gives a neutral dark). */
export function averageColor(data: ArrayLike<number>): [number, number, number] {
  let r = 0; let g = 0; let b = 0; let n = 0
  for (let i = 0; i + 3 < data.length; i += 4) { r += data[i]; g += data[i + 1]; b += data[i + 2]; n++ }
  return n ? [Math.round(r / n), Math.round(g / n), Math.round(b / n)] : [20, 19, 26]
}

/** Move `from` towards `to` so the glow drifts instead of flickering. */
export function easeColor(from: [number, number, number], to: [number, number, number], k = 0.35): [number, number, number] {
  return [0, 1, 2].map((i) => Math.round(from[i] + (to[i] - from[i]) * k)) as [number, number, number]
}

export const glowCss = (c: [number, number, number], alpha = 0.55): string => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${alpha})`
