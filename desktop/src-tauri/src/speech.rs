//! Spoken words through the system, for webviews that have no `speechSynthesis` (WebKitGTK on Linux).
//!
//! WebView2 (Windows) and WKWebView (macOS) speak with the web API directly, so on those systems this module reports
//! "unavailable" and the page never calls it. On Linux it drives `espeak-ng`/`espeak` or `spd-say` when one is
//! installed. Safety rules: no shell (the program is started directly), the argument list is fixed apart from three
//! validated values (rate, voice id, the text itself), the text always comes after `--` so it can never be read as
//! an option, and its length and characters are bounded.

use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use serde::Serialize;
use tauri::{AppHandle, Manager, Webview};

/// A sentence or a word, never a document: bounds the work a page can ask for.
pub const MAX_TEXT_CHARS: usize = 600;
const RATE_MIN: f64 = 0.5;
const RATE_MAX: f64 = 2.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Engine {
    Espeak(&'static str),
    SpdSay,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Voice {
    /// Stable id handed back to `speak` (an espeak voice name such as `en-gb`).
    pub id: String,
    pub name: String,
    /// BCP 47 style tag, e.g. `en-GB`.
    pub lang: String,
}

#[derive(Debug, thiserror::Error, PartialEq)]
pub enum SpeechError {
    #[error("no system speech engine found (install espeak-ng or speech-dispatcher)")]
    Unavailable,
    #[error("nothing to speak")]
    EmptyText,
    #[error("invalid voice")]
    BadVoice,
    #[error("could not start the speech engine: {0}")]
    Spawn(String),
}

/// Strip control characters and cap the length. `None` when nothing speakable is left.
pub fn clean_text(text: &str) -> Option<String> {
    let cleaned: String = text
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .take(MAX_TEXT_CHARS)
        .collect();
    let cleaned = cleaned.split_whitespace().collect::<Vec<_>>().join(" ");
    (!cleaned.is_empty()).then_some(cleaned)
}

/// A voice id is a short espeak-style name: letters, digits, `-`, `+`, `_`. Anything else is refused.
pub fn valid_voice(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 40
        && !id.starts_with('-')
        && id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '+' | '_'))
}

fn clamp_rate(rate: f64) -> f64 {
    if rate.is_finite() {
        rate.clamp(RATE_MIN, RATE_MAX)
    } else {
        1.0
    }
}

/// The complete argument list for an engine. Pure, so the "fixed arguments only" rule is testable.
pub fn build_args(engine: Engine, text: &str, rate: f64, voice: Option<&str>) -> Vec<String> {
    let rate = clamp_rate(rate);
    match engine {
        Engine::Espeak(_) => vec![
            "-v".into(),
            voice.unwrap_or("en").into(),
            "-s".into(),
            format!("{}", (175.0 * rate).round() as u32), // words per minute
            "--".into(),
            text.into(),
        ],
        Engine::SpdSay => vec![
            "-l".into(),
            "en".into(),
            "-r".into(),
            format!("{}", ((rate - 1.0) * 100.0).round() as i32), // -100..100
            "--".into(),
            text.into(),
        ],
    }
}

/// Parse `espeak-ng --voices=en` (a table: Pty Language Age/Gender VoiceName File Other) into English voices.
pub fn parse_espeak_voices(table: &str) -> Vec<Voice> {
    table
        .lines()
        .skip(1)
        .filter_map(|line| {
            let cols: Vec<&str> = line.split_whitespace().collect();
            let (lang, name) = (*cols.get(1)?, *cols.get(3)?);
            (lang == "en" || lang.starts_with("en-")).then(|| Voice {
                id: lang.to_string(),
                name: name.replace('_', " "),
                lang: pretty_lang(lang),
            })
        })
        .collect()
}

/// `en-gb` -> `en-GB`, `en-029` stays, `en` stays.
fn pretty_lang(tag: &str) -> String {
    match tag.split_once('-') {
        Some((l, r)) if r.len() == 2 => format!("{l}-{}", r.to_ascii_uppercase()),
        _ => tag.to_string(),
    }
}

fn find_program(names: &[&'static str]) -> Option<&'static str> {
    names.iter().copied().find(|name| {
        Command::new(name)
            .arg("--version")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .is_ok()
    })
}

fn detect() -> Option<Engine> {
    if !cfg!(target_os = "linux") {
        return None; // the other webviews speak by themselves
    }
    find_program(&["espeak-ng", "espeak"])
        .map(Engine::Espeak)
        .or_else(|| find_program(&["spd-say"]).map(|_| Engine::SpdSay))
}

/// One speaking process at a time; a new request replaces the previous one.
pub struct Speaker {
    engine: Option<Engine>,
    child: Mutex<Option<Child>>,
}

impl Speaker {
    pub fn detect() -> Self {
        Self {
            engine: detect(),
            child: Mutex::new(None),
        }
    }

    pub fn engine(&self) -> Option<Engine> {
        self.engine
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, Option<Child>> {
        self.child
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    fn halt(&self, slot: &mut Option<Child>) {
        if let Some(mut child) = slot.take() {
            let _ = child.kill();
            let _ = child.wait(); // reap, no zombie
        }
        if self.engine == Some(Engine::SpdSay) {
            // spd-say only queues work in the speech daemon; -S is its fixed "stop everything" request.
            let _ = Command::new("spd-say").arg("-S").status();
        }
    }

    pub fn speak(&self, text: &str, rate: f64, voice: Option<&str>) -> Result<(), SpeechError> {
        let engine = self.engine.ok_or(SpeechError::Unavailable)?;
        let text = clean_text(text).ok_or(SpeechError::EmptyText)?;
        if voice.is_some_and(|v| !valid_voice(v)) {
            return Err(SpeechError::BadVoice);
        }
        let program = match engine {
            Engine::Espeak(name) => name,
            Engine::SpdSay => "spd-say",
        };
        // Holding the lock over stop + start makes concurrent requests strictly ordered: the last one wins.
        let mut slot = self.lock();
        self.halt(&mut slot);
        let child = Command::new(program)
            .args(build_args(engine, &text, rate, voice))
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| SpeechError::Spawn(e.to_string()))?;
        *slot = Some(child);
        Ok(())
    }

    pub fn stop(&self) {
        let mut slot = self.lock();
        self.halt(&mut slot);
    }

    pub fn voices(&self) -> Vec<Voice> {
        let Some(Engine::Espeak(name)) = self.engine else {
            return Vec::new();
        };
        Command::new(name)
            .arg("--voices=en")
            .stdin(Stdio::null())
            .stderr(Stdio::null())
            .output()
            .map(|o| parse_espeak_voices(&String::from_utf8_lossy(&o.stdout)))
            .unwrap_or_default()
    }
}

/// What the page needs to decide whether to use this fallback.
#[derive(Serialize)]
pub struct Status {
    pub available: bool,
    pub engine: Option<&'static str>,
}

#[tauri::command]
pub fn tts_status(app: AppHandle, webview: Webview) -> Result<Status, String> {
    crate::app::require_engine_page(&app, &webview)?;
    let speaker = app.state::<Speaker>();
    let engine = speaker.engine().map(|e| match e {
        Engine::Espeak(name) => name,
        Engine::SpdSay => "spd-say",
    });
    Ok(Status {
        available: engine.is_some(),
        engine,
    })
}

#[tauri::command]
pub async fn tts_voices(app: AppHandle, webview: Webview) -> Result<Vec<Voice>, String> {
    crate::app::require_engine_page(&app, &webview)?;
    Ok(
        tauri::async_runtime::spawn_blocking(move || app.state::<Speaker>().voices())
            .await
            .unwrap_or_default(),
    )
}

#[tauri::command]
pub async fn tts_speak(
    app: AppHandle,
    webview: Webview,
    text: String,
    rate: f64,
    voice: Option<String>,
) -> Result<(), String> {
    crate::app::require_engine_page(&app, &webview)?;
    tauri::async_runtime::spawn_blocking(move || {
        app.state::<Speaker>()
            .speak(&text, rate, voice.as_deref())
            .map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub fn tts_stop(app: AppHandle, webview: Webview) -> Result<(), String> {
    crate::app::require_engine_page(&app, &webview)?;
    app.state::<Speaker>().stop();
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn text_is_cleaned_and_bounded() {
        assert_eq!(
            clean_text("  hello\n\tworld \u{0007} ").as_deref(),
            Some("hello world")
        );
        assert_eq!(clean_text("\n \t"), None);
        assert_eq!(
            clean_text(&"a".repeat(5000)).unwrap().chars().count(),
            MAX_TEXT_CHARS
        );
    }

    #[test]
    fn voice_ids_cannot_carry_options_or_shell_syntax() {
        assert!(valid_voice("en-gb"));
        assert!(valid_voice("en+f3"));
        for bad in [
            "",
            "-v",
            "--stdout",
            "en gb",
            "en;rm",
            "en$(x)",
            "a/b",
            &"x".repeat(41),
        ] {
            assert!(!valid_voice(bad), "{bad:?} must be refused");
        }
    }

    #[test]
    fn text_always_follows_the_double_dash() {
        for engine in [Engine::Espeak("espeak-ng"), Engine::SpdSay] {
            let args = build_args(engine, "--stdout; rm -rf /", 1.0, Some("en-us"));
            assert_eq!(args[args.len() - 2], "--");
            assert_eq!(args.last().unwrap(), "--stdout; rm -rf /");
        }
    }

    #[test]
    fn rate_is_clamped_and_mapped() {
        let wpm = |r| build_args(Engine::Espeak("espeak"), "x", r, None)[3].clone();
        assert_eq!(wpm(1.0), "175");
        assert_eq!(wpm(100.0), "350");
        assert_eq!(wpm(f64::NAN), "175");
        let spd = |r| build_args(Engine::SpdSay, "x", r, None)[3].clone();
        assert_eq!(spd(1.0), "0");
        assert_eq!(spd(0.5), "-50");
        assert_eq!(spd(9.0), "100");
    }

    #[test]
    fn espeak_voice_table_is_parsed_to_english_voices() {
        let table = "Pty Language       Age/Gender VoiceName          File                 Other Languages\n\
                     5  en-gb          --/M      English_(Great_Britain) en-gb               (en 2)\n\
                     2  en-us          --/M      English_(America)  en-us                (en-r 3)\n\
                     5  en             --/M      English            en                   \n\
                     5  de             --/M      German             de                   \n";
        let voices = parse_espeak_voices(table);
        assert_eq!(voices.len(), 3);
        assert_eq!(
            voices[0],
            Voice {
                id: "en-gb".into(),
                name: "English (Great Britain)".into(),
                lang: "en-GB".into()
            }
        );
        assert_eq!(voices[2].lang, "en");
    }

    #[test]
    fn without_an_engine_speaking_is_a_clear_error() {
        let speaker = Speaker {
            engine: None,
            child: Mutex::new(None),
        };
        assert_eq!(
            speaker.speak("hello", 1.0, None),
            Err(SpeechError::Unavailable)
        );
        assert!(speaker.voices().is_empty());
        speaker.stop(); // harmless
    }

    #[test]
    fn bad_input_is_refused_before_any_process_starts() {
        let speaker = Speaker {
            engine: Some(Engine::SpdSay),
            child: Mutex::new(None),
        };
        assert_eq!(speaker.speak("  ", 1.0, None), Err(SpeechError::EmptyText));
        assert_eq!(
            speaker.speak("hi", 1.0, Some("--evil")),
            Err(SpeechError::BadVoice)
        );
    }
}
