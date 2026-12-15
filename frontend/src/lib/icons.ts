/**
 * Original icon set: 24x24 grid, 1.75 stroke, round caps and joins, no fill (a few dots are tiny circles).
 * Paths are trusted constants rendered by Icon.vue; the name type makes unknown icons a compile error.
 */
const c = (cx: number, cy: number, r = 1.1) => `<circle cx="${cx}" cy="${cy}" r="${r}"/>`

export const ICONS = {
  play: '<path d="M8 5.5v13l10.5-6.5z"/>',
  'cue-prev': '<path d="M11 8l-4 4 4 4M7 12h9.5M20 7v10"/>',
  'cue-next': '<path d="M13 8l4 4-4 4M17 12H7.5M4 7v10"/>',
  'ab-loop': '<path d="M5 8h14M5 16h14M8 8v8M16 8v8"/>',
  sheet: '<path d="M5 15l7-7 7 7"/>',
  pause: '<path d="M8.5 5.5v13M15.5 5.5v13"/>',
  'skip-next': '<path d="M6 6l9 6-9 6zM18 6v12"/>',
  'skip-prev': '<path d="M18 6l-9 6 9 6zM6 6v12"/>',
  download: '<path d="M12 4v11m0 0l-4-4m4 4l4-4M5 19h14"/>',
  upload: '<path d="M12 16V5m0 0L8 9m4-4l4 4M5 19h14"/>',
  subtitles: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 12h3M13 12h4M7 15.5h6M16 15.5h1"/>',
  translate: '<path d="M4 6h9M8.5 4v2m0 0c0 3-2 6-4.5 7m2-3.5c1 1.8 3 3.5 5 4.2M14 20l4-9 4 9m-6.8-2.5h5.6"/>',
  summary: '<path d="M5 6h14M5 11h9M5 16h6"/><path d="M17 13.5l.8 1.9 1.9.8-1.9.8-.8 1.9-.8-1.9-1.9-.8 1.9-.8z"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.2-4.2"/>',
  bookmark: '<path d="M7 4.5h10a1 1 0 0 1 1 1V20l-6-4-6 4V5.5a1 1 0 0 1 1-1z"/>',
  vocabulary: '<path d="M5 5.5A1.5 1.5 0 0 1 6.5 4H19v14H6.5A1.5 1.5 0 0 0 5 19.5z"/><path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19M9 8h6"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  delete: '<path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12M10.5 11v5M13.5 11v5"/>',
  edit: '<path d="M5 19l.9-4L16.4 4.6a1.8 1.8 0 0 1 2.5 0l.5.5a1.8 1.8 0 0 1 0 2.5L9 18.1z"/><path d="M14.5 6.5l3 3"/>',
  more: c(5.5, 12, 1.2) + c(12, 12, 1.2) + c(18.5, 12, 1.2),
  'more-vertical': c(12, 5.5, 1.2) + c(12, 12, 1.2) + c(12, 18.5, 1.2),
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  refresh: '<path d="M19 12a7 7 0 1 1-2-4.9M19 4.5v4h-4"/>',
  link: '<path d="M10 14a3.5 3.5 0 0 0 5 0l3-3a3.5 3.5 0 0 0-5-5l-1 1M14 10a3.5 3.5 0 0 0-5 0l-3 3a3.5 3.5 0 0 0 5 5l1-1"/>',
  external: '<path d="M14 5h5v5M19 5l-8 8M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4"/>',
  folder: '<path d="M3.5 7a1.5 1.5 0 0 1 1.5-1.5h4l2 2.5H19A1.5 1.5 0 0 1 20.5 9.5v8A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/>',
  playlist: '<path d="M4 7h12M4 12h8M4 17h8M16 13.5v6l4.5-3z"/>',
  'playlist-add': '<path d="M4 7h12M4 12h8M4 17h6M17 13v6M14 16h6"/>',
  tag: '<path d="M4 12V5.5A1.5 1.5 0 0 1 5.5 4H12l8 8-7 7z"/><circle cx="8.5" cy="8.5" r="1"/>',
  cookies: '<path d="M20 12.5A8 8 0 1 1 11.5 4 3.5 3.5 0 0 0 15 7.5a3 3 0 0 0 5 5z"/><path d="M9 10h.01M13 14h.01M9.5 15h.01"/>',
  library: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
  save: '<path d="M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6"/>',
  repeat: '<path d="M5 11V9a3 3 0 0 1 3-3h10l-2.5-2.5M19 13v2a3 3 0 0 1-3 3H6l2.5 2.5"/>',
  volume: '<path d="M4 10v4h3l4.5 3.5v-11L7 10zM15 9.5a3.5 3.5 0 0 1 0 5M17.5 7a7 7 0 0 1 0 10"/>',
  mute: '<path d="M4 10v4h3l4.5 3.5v-11L7 10zM16 10l4 4m0-4l-4 4"/>',
  fullscreen: '<path d="M4 9V5h4M20 9V5h-4M4 15v4h4M20 15v4h-4"/>',
  pip: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><rect x="12" y="11" width="6" height="5" rx="1"/>',
  theater: '<rect x="3" y="7" width="18" height="10" rx="2"/>',
  help: '<circle cx="12" cy="12" r="8.5"/><path d="M9.7 9.6a2.4 2.4 0 1 1 3.4 2.2c-.7.4-1.1.9-1.1 1.8M12 16.6h.01"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
  warning: '<path d="M12 4l9 16H3zM12 10v4M12 17h.01"/>',
  'chevron-down': '<path d="M6 9.5l6 6 6-6"/>',
  'chevron-up': '<path d="M6 14.5l6-6 6 6"/>',
  'chevron-left': '<path d="M14.5 6l-6 6 6 6"/>',
  'chevron-right': '<path d="M9.5 6l6 6-6 6"/>',
  'arrow-left': '<path d="M19 12H5m0 0l5-5m-5 5l5 5"/>',
  'arrow-right': '<path d="M5 12h14m0 0l-5-5m5 5l-5 5"/>',
  chapters: '<path d="M4 6h2M9 6h11M4 12h2M9 12h11M4 18h2M9 18h11"/>',
  subscriptions: '<path d="M5 12a7 7 0 0 1 7 7M5 5a14 14 0 0 1 14 14"/><circle cx="6" cy="18" r="1.2"/>',
  wifi: '<path d="M4 9.5a11 11 0 0 1 16 0M7 13a6.5 6.5 0 0 1 10 0M12 17h.01"/>',
  globe: '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c2.5 2.3 2.5 13.7 0 16M12 4c-2.5 2.3-2.5 13.7 0 16"/>',
  command: '<path d="M4 17l5-5-5-5M12 18h8"/>',
  sun: '<circle cx="12" cy="12" r="3.5"/><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M18 6l-1.4 1.4M7.4 16.6L6 18"/>',
  sparkle: '<path d="M12 4l1.8 4.7L18.5 10.5l-4.7 1.8L12 17l-1.8-4.7L5.5 10.5l4.7-1.8z"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
  copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6A1.5 1.5 0 0 0 14 4.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
  video: '<rect x="3" y="6" width="13" height="12" rx="2.5"/><path d="M16 10.5l5-3v9l-5-3"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  headphones: '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3.5" y="14" width="4" height="6" rx="1.5"/><rect x="16.5" y="14" width="4" height="6" rx="1.5"/>',
  stats: '<path d="M5 20V11M10 20V5M15 20v-7M20 20V9"/>',
  'wifi-off': '<path d="M3 3l18 18M8.5 16.2a5 5 0 0 1 7 0M5 12.6a9.5 9.5 0 0 1 3.2-2M19 12.6a9.5 9.5 0 0 0-5.7-2.4M12 20h.01"/>',
  moon: '<path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z"/>',
  monitor: '<rect x="3.5" y="4.5" width="17" height="11.5" rx="2.5"/><path d="M9 20h6M12 16v4"/>',
  'check-circle': '<circle cx="12" cy="12" r="8.5"/><path d="M8.5 12.3l2.5 2.5 4.5-5"/>',
  flag: '<path d="M6 20V5M6 5h11l-2 3.5 2 3.5H6"/>',
} as const

export type IconName = keyof typeof ICONS

/** Direction-bearing glyphs are mirrored in right-to-left layouts. */
// Media transport icons (play, skip) are never mirrored: they describe playback direction, which is the same in
// every language (Material bidirectionality guidelines; YouTube and other players do the same).
export const MIRRORED: ReadonlySet<IconName> = new Set<IconName>(['chevron-left', 'chevron-right', 'arrow-left', 'arrow-right', 'playlist', 'external'])
export const iconNames = Object.keys(ICONS) as IconName[]
