import type { CommunityInfo, CommunityLang, CommunityRevision, CommunityTrack, HubStatus } from '../types'

/** Pure helpers of the Pisheyar Hub UI (account card, community picker). No DOM, no network. */

const ERROR_KEYS: Record<string, string> = {
  hub_unreachable: 'hub_err_unreachable', hub_auth: 'hub_err_auth', hub_rejected: 'hub_err_rejected', hub_quota: 'hub_err_quota', hub_schema: 'hub_err_schema',
}
/** Stable backend error code to an i18n key (unknown codes fall back to a generic message, never raw text). */
export const hubErrorKey = (code: string | null): string => (code ? ERROR_KEYS[code] ?? 'hub_err_generic' : '')

/** "3 minutes ago" in the UI language; `now` is injected so tests are deterministic. Both are epoch seconds. */
export function relativeTime(ts: number, now: number, locale: string): string {
  const diff = Math.round(ts - now)  // negative = past
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
  const abs = Math.abs(diff)
  if (abs < 45) return rtf.format(0, 'second')
  if (abs < 45 * 60) return rtf.format(Math.round(diff / 60), 'minute')
  if (abs < 22 * 3600) return rtf.format(Math.round(diff / 3600), 'hour')
  return rtf.format(Math.round(diff / 86400), 'day')
}

export type SyncLine = 'hub_st_disabled' | 'hub_st_syncing' | 'hub_st_offline' | 'hub_st_error' | 'hub_st_synced' | 'hub_st_never'
/** Which status line the sync block shows; the order is the priority (a disabled sync hides everything else). */
export function syncLine(s: HubStatus['sync']): SyncLine {
  if (!s.enabled || s.state === 'disabled') return 'hub_st_disabled'
  if (s.state === 'syncing') return 'hub_st_syncing'
  if (s.state === 'offline') return 'hub_st_offline'
  if (s.state === 'error') return 'hub_st_error'
  return s.last_sync_at ? 'hub_st_synced' : 'hub_st_never'
}

/** Default (highest rated) first, then by score, average stars, and the older revision for a stable order. */
export function sortRevisions(revs: CommunityRevision[]): CommunityRevision[] {
  return [...revs].sort((a, b) =>
    Number(b.is_default) - Number(a.is_default) || b.score - a.score || (b.stars_average ?? 0) - (a.stars_average ?? 0) || a.id - b.id)
}

/** The revision preselected in the picker: the user's remembered pick, else the default, else the first. */
export function initialRevision(track: CommunityTrack): number | null {
  const sorted = sortRevisions(track.revisions)
  const ids = new Set(sorted.map((r) => r.id))
  if (track.selected_revision_id !== null && ids.has(track.selected_revision_id)) return track.selected_revision_id
  return (sorted.find((r) => r.is_default) ?? sorted[0])?.id ?? null
}

/** Model and provider as one short label, e.g. "gemini-2.5-flash (gemini)". Empty when the upload carried no info. */
export function modelLabel(r: CommunityRevision): string {
  const model = r.meta?.model?.trim(); const provider = r.meta?.provider?.trim()
  return model ? (provider && provider !== model ? `${model} (${provider})` : model) : provider ?? ''
}

/** Languages the picker offers: those with community revisions. Missing-locally ones come first (they need it most). */
export function pickerLangs(info: CommunityInfo): CommunityLang[] {
  const langs = (['fa', 'en'] as CommunityLang[]).filter((l) => info.tracks[l]?.revisions.length)
  return langs.sort((a, b) => Number(info.tracks[a]!.has_local) - Number(info.tracks[b]!.has_local))
}
/** True when the picker should open on its own: something exists in the community that is missing locally. */
export const missingLocally = (info: CommunityInfo): boolean => info.available && pickerLangs(info).some((l) => !info.tracks[l]!.has_local)

/** Stars as a compact string ("4.5 (12)"); "–" when nobody voted yet. */
export const starsLabel = (r: CommunityRevision): string => (r.stars_average === null || !r.stars_count ? '–' : `${r.stars_average.toFixed(1)} (${r.stars_count})`)
