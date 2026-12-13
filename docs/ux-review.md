# Pardeh UX review (first-time user walkthrough)

Findings from walking each flow as a new user, and what was done about each. Severity: H high, M medium, L low.

| Flow | Friction | Sev | Resolution |
|---|---|---|---|
| Add URL | URL box and file import were always visible and looked like an admin form | M | "Add video" opens a compact panel; empty library shows an illustrated empty state with one instruction |
| Add URL | Success gave no feedback | M | Toast "added to the queue" plus live ring on the card |
| Cookies | YouTube bot check showed as a silent 0% job | H | Error classified as non-retryable; job tray shows a Persian explanation and a "Set cookies" button; cookies wizard (paste/drop file/test/delete) and companion extension |
| Download | Progress only in a separate panel | H | Progress ring on the thumbnail and elastic progress buttons in place, backed by the same SSE job stream |
| Playlist import | No aggregate state | M | Playlist header shows n/m download progress; album-style playlist page with durations |
| Watch | Errors appeared as a red line at the top | H | Toast system (sticky errors with retry and expandable details) |
| Watch | Side panel looked like a form; empty category/tag inputs | M | Title/meta under player, subtitle track list with sources, chip inputs with autocomplete, quiet delete, "up next" rail |
| Subtitles | Unclear where a track came from | H | Each track shows its source (manual, YouTube auto, Whisper, translated by provider, recovered) |
| Subtitles | Generate/translate buttons gave no sense of progress | H | Elastic progress buttons with stage text, real percentages, cancel, inline error and retry |
| Translate | Local model slow on 4 GB GPU; no feedback | H | Smaller context, keep-alive, streaming progress, "Test translation" with speed and recommendation, fast Google default |
| Library | No sense of what to resume | M | "Continue watching" hero and rail with resume bars; shelves per category |
| Settings | Long technical form, secrets and cookies mixed in | M | Grouped cards; cookies card separate; masked keys; test buttons |
| Data safety | Replacing/emptying the DB crashed the app | H | Versioned migrations with automatic backup, schema self-heal, "Rescan media folder" recovery |
| Language | Persian-first but some strings English | L | All new strings in both languages; RTL-aware fills and animations |

Open items: thumbnail previews on the scrubber, keyboard-only drag-and-drop for playlist reordering, in-app subtitle cue editor.
