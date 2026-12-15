# Pisheyar UI redesign

## Audit of the previous UI (problem list)

1. **No light theme and no token layer.** One hard-coded dark palette (ink/amber), colours repeated as literals (`#000`, `rgba(255,255,255,.04)`, burgundy gradients) in 12 files.
2. **Amber used for everything** (active tab, focus, progress, links, selection), so the call to action did not stand out and the app did not look like the site (indigo + amber CTA).
3. **Contrast problems.** White text over the amber progress fill (about 2:1), dim muted text on tiles, native checkboxes and selects out of style.
4. **Page titles glued to the header** (Vocabulary, Stats), no shared page-head, inconsistent title sizes.
5. **Library:** six unrelated controls in one wrapped row, no selection or bulk actions, rail-only skeleton, badges overlapping (duration forced `direction: ltr`, so its logical inset flipped and it collided with the comprehension badge).
6. **Narrow windows:** the six sections shrank to icons in the header; touch targets under 44px; fixed overlays (tray, mini player) covered content.
7. **Dialogs:** the command palette had no focus trap and did not return focus; no confirm dialog component for bulk destructive actions.
8. **Empty states:** a stage-curtain illustration that did not belong to the brand; thumbnails without an image were empty boxes.
9. **Toasts for background failures** (initial loads, refreshes) and no sign of the engine/internet state anywhere.
10. **Accessibility gaps:** no skip link, icon buttons relying on `title`, no live region for connection changes, focus ring colour tied to amber.
11. **Noise overlay** (`body::before` with an SVG turbulence filter and blend mode) painted on every frame for a purely decorative effect.

## Design system

- Files: `src/styles/tokens.css` (colour, type, space, radius, elevation, motion), `base.css` (reset, forms, chips, segmented, cards, skeleton, empty, tooltip), `buttons.css` (Button, Menu), `progress.css`, `library.css`, `watch.css`, `overlays.css` (toasts, tray, dialog, palette, mini player).
- Brand: indigo family from the landing (`#4f46d8` light, `#8d85f7` text / `#5b52e6` solid on dark), ink `#15122e`, night `#0e0c24`, paper `#f4f3fa`. Amber `#f59a4e` is reserved for the primary call to action and the playhead; text-sized amber is `#a34a04` on light for AA.
- Light, dark and automatic theme (`data-theme` or `prefers-color-scheme`); header button cycles auto, light, dark and persists in `oly.theme`. The video stage and the library hero are always dark (`.on-dark` token scope).
- Type: Vazirmatn 400/500/700/800 for both scripts, scale `--fs-xs..--fs-3xl`, line-height 1.75 body / 1.35 headings.
- Components: buttons (primary/secondary/ghost/danger, sm/md, round with required label), inputs and selects (one height, indigo focus ring), segmented control, switch, cards/panels, tabs, menus, `ConfirmDialog` (focus trap, Escape, focus returns to the opener, `lib/dialog.ts`), toasts (live region), `[data-tip]` tooltips, skeleton grid, badges, progress, `EmptyState` (brand mark illustration).
- Layout: sticky glass header; at 720px and below the sections become a bottom tab bar; tray, mini player and save bar sit above it. Reduced motion is respected globally; focus rings are 2px, 2px offset; all icon-only buttons carry `aria-label`.
- Watch page: the player is the hero (always dark, controls `dir=ltr`, transport icons never mirrored), transcript beside it on wide windows and below on narrow ones, keyboard shortcuts unchanged.
- Library: page head with count, select mode with bulk mark watched / add to playlist / delete (confirm dialog, `Promise.allSettled`, idempotent), filters as a segmented control, skeleton grid.
- Brand cleanup: curtain artwork removed from the empty state, splash screen and placeholders (the mark is the neutral placeholder).

## Connection and offline behaviour

- `lib/connection.ts`: engine state (connected, reconnecting after one failed call, disconnected after two) fed by every API call, the SSE stream and a single-flight `/api/health` probe (4 s timeout, 2 s doubling to 30 s with jitter while failing, 20 s while healthy, paused while the tab is hidden, stopped on unmount). Internet state from `navigator.onLine` plus a fault flag set by online-only failures. Header icon: dot colour is the engine, the wifi glyph is crossed out offline; popover with details and "retry now"; a polite live region announces changes only.
- No toasts for connection changes or background loads (`quietError`); user-initiated actions still toast. When the engine is unreachable a calm inline banner shows and the last loaded data stays. Views reload when the engine or internet returns.
- Online-only controls (add URL download, subscriptions follow, downloader update) are disabled with an inline explanation when offline.
- `public/sw.js` never touches `/api/*`; navigations are network first, small shell files network first with cached fallback, hashed assets cache first; cache bumped to v5.
