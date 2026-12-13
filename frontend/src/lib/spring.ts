/** Damped-spring easing sampled into a CSS `linear()` easing (slight overshoot, then settles). */
export function springSamples(stiffness = 170, damping = 12, n = 28, duration = 1): number[] {
  const w0 = Math.sqrt(stiffness); const zeta = damping / (2 * w0)
  const out: number[] = []
  for (let i = 0; i <= n; i++) {
    const t = (i / n) * duration * 4  // simulate 4 time units, mapped onto the full animation
    if (zeta < 1) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta)
      out.push(1 - Math.exp(-zeta * w0 * t) * (Math.cos(wd * t) + (zeta * w0 / wd) * Math.sin(wd * t)))
    } else out.push(1 - Math.exp(-w0 * t) * (1 + w0 * t))
  }
  out[0] = 0; out[n] = 1
  return out
}

export const springEasing = (...a: Parameters<typeof springSamples>): string =>
  `linear(${springSamples(...a).map((v) => v.toFixed(3)).join(', ')})`

/** Publishes the easing as --spring (falls back to a bouncy cubic-bezier where linear() is unsupported). */
export function installSpring(): void {
  const ok = typeof CSS !== 'undefined' && CSS.supports?.('transition-timing-function', 'linear(0, 1)')
  document.documentElement.style.setProperty('--spring', ok ? springEasing(170, 11, 30) : 'cubic-bezier(.34,1.56,.64,1)')
}
