# Pisheyar design system

One visual language for the desktop web app, the landing site and the Flutter mobile app. The source of truth in code is
`frontend/src/styles/tokens.css` (colour, type, space, radius, motion) and `frontend/src/styles/player.css` (player). The mobile app
follows this document; where a value below is given in CSS units, use the same number in logical pixels.

**Direction.** Pisheyar is a reading room for subtitles: deep indigo "night" and warm paper surfaces, with amber used like a highlighter pen
(the thing you act on or the word you are reading). The product's own material, English and Persian subtitle words, is the decoration:
words drift, one lights up amber and becomes its translation. Everything else stays quiet. Daily use must be calmer than the landing.

## 1. Tokens

### 1.1 Colour

Semantic names are stable across themes; never hard-code hex in a component.

| Token | Dark | Light | Use |
|---|---|---|---|
| `bg` | `#0e0c24` | `#f4f3fa` | page background |
| `surface` | `#171437` | `#ffffff` | cards, panels, menus |
| `surface-2` | `#211d4a` | `#ecebf8` | inputs, chips, segmented tracks |
| `surface-3` | `#2a2660` | `#e1dff3` | skeletons, pressed state |
| `line` | `#34306b` | `#d6d3ea` | borders |
| `line-soft` | white 7 % | ink 7 % | card hairlines |
| `text` | `#f6f5ff` | `#15122e` | body |
| `muted` | `#aca7d6` | `#5a5675` | secondary text |
| `indigo` | `#8d85f7` | `#4f46d8` | selection, links, focus, active tab |
| `indigo-solid` | `#5b52e6` | `#4f46d8` | filled selection (segmented, chips) |
| `cta` / `amber` fill | `#f59a4e` | `#f59a4e` | the one primary action per view, the played part of the seek bar |
| `on-cta` | `#1b1206` | `#1b1206` | text on amber |
| `amber` (text) | `#f59a4e` | `#a34a04` | amber text and icons (AA on the surface) |
| `danger` | `#ff8a7a` | `#c4301f` | destructive and errors |
| `ok` | `#6fd69a` | `#17763f` | success, "known" |
| `info` | `#86b9ff` | `#1d5fc4` | new-word underline |
| `focus` | `#b3adff` | `#4f46d8` | 2 px focus ring, 2 px offset |

Contrast (WCAG 2.2 AA, measured): text on bg 16.3 / 15.9, muted on bg 7.6 / 6.4, amber text on bg 9.0 / 5.3, on-cta on cta 9.4.
The video stage is always dark (`on-dark` scope): `surface #171437`, `text #f6f5ff`, scrim `rgba(8,6,24,.72)`.

Brand gradient (mark ring, never behind text): `#ffd08a` to `#f59a4e` to `#e0503f`, 135 degrees.

### 1.2 Type

Typeface: **Vazirmatn** (one family, Persian and Latin, weights 400, 500, 700, 800). Fallback: system UI.
Persian text uses the same size as Latin; give Persian body 1.75 line height, headings 1.35.

| Step | Size | Weight | Use |
|---|---|---|---|
| xs | 12.5 | 500 | chips, captions, kbd |
| sm | 14 | 400/500 | secondary text, buttons, controls |
| md | 16 | 400 | body (base 15 on desktop, 16 on mobile) |
| lg | 18.5 | 700 | section titles |
| xl | 22 | 700 | page and sheet titles |
| 2xl | 24 to 32 | 800 | page H1 |
| 3xl | 29 to 48 | 800 | hero title |

Numbers (time, counts) use tabular figures. Latin runs inside Persian text are wrapped in bidi isolates.

### 1.3 Space, radius, elevation

Space (4 px base): 4, 8, 12, 16, 24, 32, 48. Page gutter: `clamp(12, 3vw, 32)`. Max content width 1560.

Radius: sm 8 (chips inside controls), md 12 (inputs, buttons), lg 16 (cards, menus), xl 22 (player, dialogs, sheets), full 999 (pills, round buttons).

Elevation (dark / light):

| Level | Shadow | Use |
|---|---|---|
| 1 | `0 1px 2px` 35 % / 8 % | resting card |
| 2 | `0 10px 24px -12px` 60 % / 28 % | hover, toasts, sticky bars |
| 3 | `0 24px 56px -14px` 70 % / 36 % | dialogs, menus, word card, player |

Cards also carry a 1 px `line-soft` outline; the word card adds a 1 px `indigo-soft` ring.

### 1.4 Motion

Only `transform` and `opacity` animate (plus a one-off box-shadow colour glow in theatre mode). Nothing shifts layout.
`prefers-reduced-motion` (and the mobile "reduce motion" setting): durations collapse to 0, loops stop, canvases draw one still frame.

| Token | Value | Use |
|---|---|---|
| `dur-1` | 120 ms | press, hover colour |
| `dur-2` | 200 ms | menus, tooltips, fades |
| `dur-3` | 350 ms | cards, page enter, controls fade |
| `dur-4` | 600 ms | progress fill, celebratory moments |
| `ease` | `cubic-bezier(.2,.7,.2,1)` | default (decelerate) |
| `ease-in` | `cubic-bezier(.4,0,1,1)` | leaving (fast) |
| `spring` | damped spring, slight overshoot (`linear()` sampled, stiffness 170, damping 11) | pills, toggles, badges |

Patterns: page enter 10 px rise + fade (340 ms), leave fade only (100 ms), only when the path changes. List items rise 12 px with a
38 ms stagger, capped at 8 items. Controls and title bar fade together after 2.5 s without input (300 ms, 6 to 8 px drift).
Dialog and menu: scale .97 to 1 plus fade (180 to 220 ms). Sheet: slide from the bottom edge (300 ms).

## 2. Player spec

### 2.1 Surface

- Always dark. Radius xl (0 in fullscreen and theatre). Video letterboxed on `#05040f`.
- Top bar: video title, 1 line, fades with the controls. Bottom: scrub bar and one control row on a bottom gradient scrim (`rgba(8,6,24,.94)` to transparent).
- Controls hide after 2.5 s of stillness while playing; they stay while paused, while a menu is open, while scrubbing. Cursor hides with them.
- First tap on touch only wakes the controls; a tap with controls visible toggles play. Double tap: left third seeks back 10 s, right third forward 10 s, centre toggles fullscreen.
- A small status pill (HUD) confirms keyboard and gesture actions: "+10 s", "1.5x", "Muted", subtitle mode. One at a time, 900 ms.

### 2.2 Seek bar

Rail 4 px (grows to about 7 px on hover, focus, drag), played part amber gradient, buffered white 34 %, rail white 22 %.
Knob 15 px white with a 4 px amber halo, visible on hover, focus and drag. Chapter starts are 3 px notches in the rail colour of the scrim.
Bookmarks are 7 px amber dots under the rail. An A-B section is an indigo band with white end caps.
Hover tooltip (above the rail, clamped inside it): sprite thumbnail (tile from the video's sprite sheet), chapter title, time.
Keyboard: arrows 5 s (15 s with Shift), Home, End. `role=slider`, `aria-valuetext` = time and chapter.

### 2.3 Control row

Left to right (always LTR order, also in RTL): previous line, **play** (46 px amber circle, the one amber fill), next line, previous and next video
(only inside a playlist), mute and volume, time `0:09 / 0:40`, current chapter name. Right: subtitles (icon and mode chip `EN+FA`), speed `1x`,
repeat line, A-B loop, theatre, fullscreen, more (audio only, sleep timer, bookmark, picture in picture, shortcuts).
Icon buttons 40 px (44 px on touch), round, hover fill white 15 %, active state amber. Narrow players (under 700 px wide) move repeat, A-B and theatre
into More; under 470 px they also move speed, mute and line jumps.

### 2.4 Subtitles

- Dual by default: Persian line above the English line (order is a setting), both centred, max width 38 em, balanced line breaks, `unicode-bidi: isolate`. Persian lines are RTL, English LTR. Latin and maths inside Persian are isolated.
- Size: `clamp(13.6, 2.2 % of player width + 2.4, 40) px` times the user's size factor (60 to 220 %). Persian 600 weight, English 84 % size, 500 weight. Line height 1.62.
- Position: bottom offset 8 % of the player height (user setting 0 to 60 %); lifts by about 3.6 rem while the controls are visible, so they never collide.
- Looks (user setting): **box** (default): `rgba(8,6,24,.78)` box, radius .42 em, padding .06 em by .62 em; **soft**: same box at 40 % with a 1 px text shadow; **shadow**: no box, a triple black glow (`0 0 2px #000, 0 0 5px rgba(0,0,0,.95), 0 1px 12px rgba(0,0,0,.85)`).
- Modes: dual, English only, Persian only, off. Persian blur (hold H to reveal) for listening practice.
- Words: every English word is a button. Hover: amber 30 % background. Status underline: new = dotted info blue, learning = amber, known = dimmed.
- Subtitles live inside the player root, so they survive fullscreen.

### 2.5 Word card

- Opens on tap or click of an English word (video or transcript); playback pauses and resumes on close if it was playing. Esc closes.
- Desktop: 320 px wide, radius xl, anchored horizontally on the word, vertically clear of the whole subtitle block (above it when there is room, otherwise below), 14 px arrow pointing at the word. Enter: 6 px rise, scale .96 to 1, 220 ms.
- Mobile (under 720 px): bottom sheet, full width, radius xl on top corners, dim scrim, 38 by 4 grip, drag down 90 px to dismiss, max height 70 %.
- Content: word (xl, 800, LTR), Persian meaning (lg, 600, RTL), the sentence with a 2 px amber leading rule, skeleton lines while the meaning loads, retry on error.
- Actions: **Save to vocabulary** (amber, primary), **I know this word** (secondary), link to vocabulary. A named slot area follows them for additions such as a speaker button, and a slot sits under the meaning for pronunciation.

### 2.6 Transcript

Side panel (390 px, sticky beside the video on wide screens; on phones the player is sticky under the header and the transcript fills the rest of the screen).
Active line: indigo 10 % background and a 3 px indigo leading rule; it follows playback with a smooth scroll of the list only. Any manual scroll pauses following for a few
seconds; a "follow" button (amber pill) returns. Click a timestamp to seek. English and Persian per row, Persian muted until active.

### 2.7 Shortcuts (cheatsheet on `?`)

Playback: Space / K, arrows (5 s), J / L (10 s), up / down (volume), M, `<` `>` (speed), N / P. Subtitles: S (mode), C, E, H (reveal), Shift+H (blur), `[` `]` (sync), **Shift+S (pronounce)**. Practice: `,` `.` (previous and next line), R (repeat line), V (A-B loop: press once for A, again for B, again to clear), A (pause after each line), B (bookmark). View: F, T, I, Ctrl+K, `?`.

`S` has one meaning: cycle the subtitle mode. Pronouncing with the system voice is `Shift+S` (selected text, else the hovered word, else the current English line; handled in `lib/speakTarget.ts`, and the player ignores Shift+S). The speaker buttons on the word card, transcript lines, vocabulary, review cards and the player controls do the same.

Remembered per device: subtitle mode, size, position, look, order, volume, mute, speed, theatre, transcript open state, audio-only.

## 3. Components in brief

- **Buttons**: 38 px high (34 small), radius md; primary = amber fill, secondary = surface-2 with line border, ghost, danger. One amber button per view. Round icon buttons 40 px.
- **Segmented control**: track surface-2, radius md, selected segment indigo-solid with white text.
- **Chips**: radius full, 12.5 px; status chips (generated, translated) amber-soft.
- **Inputs**: 38 px, radius md, 1 px line, focus = indigo border and 3 px indigo-soft ring.
- **Toast**: surface, radius lg, 3 px leading colour bar (indigo, ok, danger), enters with a spring rise.
- **Dialog**: surface, radius xl, scrim 62 %, focus trapped, Esc cancels.
- **Job pipeline**: download, transcribe, translate as three nodes (24 px) joined by a 2 px link that fills with real progress (scaleX); the current node pings softly; finished nodes turn green with a check; a failed one turns red. Jobs outside this flow show only the progress ring and bar.
- **Skeleton**: surface-2 block with a moving highlight band (transform), never a size change.
- **Empty state**: the mark in a soft glow, two quiet subtitle lines that breathe, a context badge, one action; a very dim word field behind it.
- **Focus**: every control shows the 2 px focus ring; never remove it.

## 4. Background motif: the word field

A field of English and Persian subtitle words drifting slowly in reading direction (right to left for Persian UI). Now and then one word lights amber and cross-fades into its pair.

| Property | Value |
|---|---|
| Words | 5 to 16, scaled to area; sizes 15 to 24 px, weight 700 |
| Speed | 3 to 8 px per second |
| Ink | `--wf-ink` (indigo `141,133,247` dark, `79,70,216` light), alpha 7 to 12 % |
| Highlight | amber, alpha up to 30 %, one at a time, about every 4.5 s, 3.2 s long |
| Fade | masked away on the side where text sits (toward the reading edge) |
| Where | home hero (over the poster), empty states, splash and loaders. **Never** behind the player, transcript, lists, forms or settings |
| Plus | on the home page only, a soft aurora: three radial blobs (indigo, amber, lilac) drifting 46 to 70 s per cycle, masked out toward the bottom |
| Mobile (Flutter) | same words and timings in a `CustomPainter` on a `Ticker`; 20 fps cap; pause when the route is covered, the app is in the background, or the screen is off; one still frame under reduce motion; setting "Animated background" (on by default) |

Performance rules: cap device pixel ratio at 1.25, 20 frames per second, no filters or blur on canvases, pause when hidden or off-screen. Measured in headless Edge at 1440x900 over 15 s after a 5 s settle (Performance.getMetrics main-thread TaskDuration; the OFF baseline is mostly headless idle overhead): home with word field and aurora ON 9.4% task time and 1.4% script; home OFF 8.2% and 1.3%; empty state ON 6.8% and 1.0%; watch page (no background mounted) 9.4% and 0.6%. The background therefore costs about one percent of one core. JS heap stays under 5 MB.

## 5. Splash and loading

Splash: night background `#0e0c24`, the mark (84 px) breathing (scale 1 to 1.06, 2.4 s), the wordmark, two ghost subtitle lines that fill in turn. Minimum 600 ms, then fade out with a slight scale (500 ms).
Page loading: the mark over the same two lines and the text "Getting ready". Lists load as skeleton cards with a 40 ms stagger.

## 6. Layout

- Desktop header: brand, a pill tab bar with a sliding highlight, quick search, status area (connection first), jobs, theme, language, settings. Width 720 and below: the tab bar moves to the bottom (62 px, safe-area aware); the header keeps brand and tools.
- Watch page: video on the left (RTL: right), transcript column 390 px, subtitle-source area under the video, then title, info and tool cards. Theatre mode: full-bleed video, ambient glow from the picture.
- Breakpoints: 720 (phone layout), 1000 (single column watch page), 1180 (compact search button). Verified from 360 to 1920 px.
- Direction: logical properties throughout; transport controls and the seek bar stay LTR in RTL.
