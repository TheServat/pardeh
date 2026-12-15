/** The page-wide speech controller, wired to the real engines and the saved preferences. */
import { prefs } from './prefs'
import { createSpeech, detectEngine, domMediaPauser } from './tts'

export const speech = createSpeech({ engine: () => detectEngine(), prefs: () => prefs.speech, media: domMediaPauser() })
