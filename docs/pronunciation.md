# Pronunciation with system voices

A speaker button next to an English word or line speaks it with the voices of the operating system. Nothing is sent
anywhere and no model is downloaded.

## Where

The word card (opens on a click in the player or the transcript), each row of the vocabulary list and the review cards
(word and sentence), every English line of the transcript, and a *Pronounce* button in the player controls for the line on
screen. Keyboard: **S** speaks the selected text, else the word under the pointer, else the current English line (on a
review card: its word). The shortcut is ignored while typing and with Ctrl/Alt/Cmd.

## Engines

| System | Engine |
|---|---|
| Windows (WebView2), macOS (WKWebView), browsers | the Web Speech API (`speechSynthesis`) |
| Linux (WebKitGTK has none) | the desktop shell: `espeak-ng` / `espeak`, else `spd-say`, when one is installed |

The shell fallback (`desktop/src-tauri/src/speech.rs`) never uses a shell: the program is started directly with a fixed
argument list, only the rate, a validated voice id (`[A-Za-z0-9+_-]`, max 40, no leading `-`) and the text vary, the text
always follows `--`, and its length and characters are bounded (600 characters, control characters removed). One
process at a time: a new request replaces the previous one. With no engine installed the buttons are disabled with the
tooltip "No English voice is installed on this system".

## Behaviour

* A new utterance cancels the previous one; a late "ended" event of a cancelled utterance is ignored (sequence number).
  Pressing the same button again stops it.
* Settings > Pronunciation: voice (English voices only, "System default"), speed 0.5x to 2x, accent (American or British,
  each offered only if such a voice is installed; ignored when a voice is chosen explicitly), *Test voice* (uses the
  unsaved values) and *Pause the video while speaking* (off by default; only videos that were playing are resumed).
* Saved in the engine's settings (`tts_voice`, `tts_rate`, `tts_accent`, `tts_pause_video`). A voice id that no longer
  exists falls back to the default voice.
* Accessible: real buttons with an `aria-label` naming the text, `aria-pressed` while speaking, Persian and English
  strings, RTL layout. The shell fallback cannot report when the process ends, so its "speaking" state and the video
  resume use an estimate from the text length.
* Add voices in the system's own speech settings (Windows: *Settings > Time & language > Speech*; macOS: *Accessibility >
  Spoken Content*; Linux: install `espeak-ng`).
