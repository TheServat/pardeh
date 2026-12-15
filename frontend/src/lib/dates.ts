import { locale } from '../i18n'

/**
 * Date and time of a unix timestamp (seconds) for display. Persian shows the Solar Hijri calendar with Persian digits,
 * always in Tehran time; other languages use the system format. Empty for a missing timestamp.
 */
export function formatWhen(ts: number | null | undefined): string {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  return locale.value === 'fa' ? d.toLocaleString('fa-IR-u-ca-persian', { timeZone: 'Asia/Tehran' }) : d.toLocaleString()
}
