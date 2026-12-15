//! Pisheyar's helper around the tinyasr speech recognizer (GPL-3.0-or-later, https://github.com/dkaraush/tinyasr).
//!
//! One process per transcription job. The backend starts it with a fixed argument list (no shell), reads JSON lines
//! from stdout and stops the job by killing the process, so there is no cancel protocol to get wrong.
//!
//!   oly-tinyasr --cpu
//!   oly-tinyasr --model en-fa.tzf --vad silero_vad.onnx --audio clip.wav [--lang fa|en|auto] [--beam 4] [--threads 2]
//!
//! `--audio -` reads raw signed 16-bit little-endian mono 16 kHz PCM from stdin instead of a WAV file.
//!
//! Output, one JSON object per line (stdout, flushed per line):
//!   {"type":"ready","langs":["en","fa"],"duration":12.3,"load_s":0.4}
//!   {"type":"segment","lang":"fa","start":0.5,"end":4.1,"text":"...","words":[{"s":0.5,"e":0.9,"t":"...","j":false}]}
//!   {"type":"progress","position":4.2,"duration":12.3}
//!   {"type":"done","segments":3,"words":21,"elapsed_s":0.2}
//!   {"type":"error","code":"bad_audio","message":"..."}      (exit status 2; a crash exits non-zero without "done")
use std::io::{Read, Write};
use std::path::Path;
use std::process::ExitCode;
use std::time::Instant;

const MAX_MODEL_BYTES: u64 = 512 << 20;
const MAX_AUDIO_SECONDS: usize = 12 * 3600;
const SAMPLE_RATE: usize = 16_000;

struct Args {
    model: String,
    vad: String,
    audio: String,
    lang: String,
    beam: usize,
    threads: usize,
}

enum Command {
    Cpu,
    Run(Args),
}

fn json_str(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            '\r' => o.push_str("\\r"),
            '\t' => o.push_str("\\t"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

fn emit(line: &str) {
    let mut out = std::io::stdout().lock();
    // A closed pipe means the backend is gone (job cancelled): stop quietly.
    if writeln!(out, "{line}").and_then(|_| out.flush()).is_err() {
        std::process::exit(3);
    }
}

fn fail(code: &str, message: &str) -> ExitCode {
    emit(&format!("{{\"type\":\"error\",\"code\":{},\"message\":{}}}", json_str(code), json_str(message)));
    ExitCode::from(2)
}

fn parse_args() -> Result<Command, String> {
    let mut it = std::env::args().skip(1);
    let (mut model, mut vad, mut audio) = (None, None, None);
    let (mut lang, mut beam, mut threads) = ("auto".to_string(), 4usize, 2usize);
    while let Some(flag) = it.next() {
        if flag == "--cpu" {
            return Ok(Command::Cpu);
        }
        let mut value = || it.next().ok_or_else(|| format!("{flag} needs a value"));
        match flag.as_str() {
            "--model" => model = Some(value()?),
            "--vad" => vad = Some(value()?),
            "--audio" => audio = Some(value()?),
            "--lang" => lang = value()?.to_ascii_lowercase(),
            "--beam" => beam = value()?.parse().map_err(|_| "--beam must be a number".to_string())?,
            "--threads" => threads = value()?.parse().map_err(|_| "--threads must be a number".to_string())?,
            other => return Err(format!("unknown argument {other}")),
        }
    }
    if !(1..=8).contains(&beam) {
        return Err("--beam must be 1 to 8".into());
    }
    if !(1..=64).contains(&threads) {
        return Err("--threads must be 1 to 64".into());
    }
    let ok_lang = lang == "auto" || (!lang.is_empty() && lang.len() <= 16 && lang.chars().all(|c| c.is_ascii_lowercase() || c == '_'));
    if !ok_lang {
        return Err("--lang must be auto or a language code".into());
    }
    match (model, vad, audio) {
        (Some(model), Some(vad), Some(audio)) => Ok(Command::Run(Args { model, vad, audio, lang, beam, threads })),
        _ => Err("--model, --vad and --audio are required".into()),
    }
}

fn read_model(path: &str, what: &str) -> Result<Vec<u8>, String> {
    let p = Path::new(path);
    let meta = std::fs::metadata(p).map_err(|e| format!("{what}: {e}"))?;
    if !meta.is_file() || meta.len() == 0 || meta.len() > MAX_MODEL_BYTES {
        return Err(format!("{what} is not a usable file"));
    }
    std::fs::read(p).map_err(|e| format!("{what}: {e}"))
}

/// Signed 16-bit little-endian samples scaled to [-1, 1) (a trailing odd byte is ignored).
fn pcm16(bytes: &[u8]) -> Vec<f32> {
    bytes.as_chunks::<2>().0.iter().map(|c| f32::from(i16::from_le_bytes(*c)) / 32768.0).collect()
}

/// Mono 16 kHz samples from a RIFF/WAVE file (PCM 16-bit or float 32-bit). Anything else is refused: the backend
/// converts with ffmpeg first, so a different format is a bug to report, not something to resample here.
fn parse_wav(b: &[u8]) -> Result<Vec<f32>, String> {
    if b.len() < 12 || &b[0..4] != b"RIFF" || &b[8..12] != b"WAVE" {
        return Err("not a WAV file".into());
    }
    let (mut pos, mut fmt, mut data) = (12usize, None, None);
    while pos + 8 <= b.len() {
        let id = &b[pos..pos + 4];
        let size = u32::from_le_bytes([b[pos + 4], b[pos + 5], b[pos + 6], b[pos + 7]]) as usize;
        let body = pos + 8;
        // A streamed WAV (ffmpeg to a pipe) may declare 0xFFFFFFFF; clamp to what is there.
        let end = body.saturating_add(size).min(b.len());
        if id == b"fmt " && end - body >= 16 {
            let f = &b[body..end];
            fmt = Some((u16::from_le_bytes([f[0], f[1]]), u16::from_le_bytes([f[2], f[3]]), u32::from_le_bytes([f[4], f[5], f[6], f[7]]), u16::from_le_bytes([f[14], f[15]])));
        } else if id == b"data" {
            data = Some(&b[body..end]);
            break;
        }
        pos = end + (size & 1);
    }
    let (tag, channels, rate, bits) = fmt.ok_or("no fmt chunk")?;
    let data = data.ok_or("no data chunk")?;
    if channels != 1 || rate != SAMPLE_RATE as u32 {
        return Err(format!("need mono 16000 Hz audio, got {channels} channel(s) at {rate} Hz"));
    }
    let samples: Vec<f32> = match (tag, bits) {
        (1, 16) => pcm16(data),
        (3, 32) => data.as_chunks::<4>().0.iter().map(|c| f32::from_le_bytes(*c)).collect(),
        _ => return Err(format!("unsupported WAV format {tag} with {bits} bits")),
    };
    Ok(samples)
}

fn read_audio(path: &str) -> Result<Vec<f32>, String> {
    let samples = if path == "-" {
        let mut raw = Vec::new();
        std::io::stdin().lock().read_to_end(&mut raw).map_err(|e| format!("stdin: {e}"))?;
        pcm16(&raw)
    } else {
        let meta = std::fs::metadata(path).map_err(|e| format!("audio: {e}"))?;
        if !meta.is_file() {
            return Err("audio is not a file".into());
        }
        parse_wav(&std::fs::read(path).map_err(|e| format!("audio: {e}"))?)?
    };
    if samples.is_empty() {
        return Err("the audio has no samples".into());
    }
    if samples.len() > MAX_AUDIO_SECONDS * SAMPLE_RATE {
        return Err("the audio is longer than 12 hours".into());
    }
    Ok(samples)
}

fn cpu_report() -> String {
    #[cfg(target_arch = "x86_64")]
    {
        format!(
            "{{\"type\":\"cpu\",\"arch\":\"x86_64\",\"avx2\":{},\"fma\":{},\"avx512\":{}}}",
            is_x86_feature_detected!("avx2"),
            is_x86_feature_detected!("fma"),
            is_x86_feature_detected!("avx512f")
        )
    }
    #[cfg(target_arch = "aarch64")]
    {
        "{\"type\":\"cpu\",\"arch\":\"aarch64\",\"avx2\":false,\"fma\":true,\"avx512\":false,\"neon\":true}".to_string()
    }
    #[cfg(not(any(target_arch = "x86_64", target_arch = "aarch64")))]
    {
        "{\"type\":\"cpu\",\"arch\":\"other\",\"avx2\":false,\"fma\":false,\"avx512\":false}".to_string()
    }
}

fn run(a: Args) -> ExitCode {
    let t0 = Instant::now();
    let (asr, vad) = match (read_model(&a.model, "model"), read_model(&a.vad, "vad")) {
        (Ok(m), Ok(v)) => (m, v),
        (Err(e), _) | (_, Err(e)) => return fail("bad_model", &e),
    };
    let audio = match read_audio(&a.audio) {
        Ok(s) => s,
        Err(e) => return fail("bad_audio", &e),
    };
    let mut models = match tinyasr::Models::load(tinyasr::Files { asr: &asr, vad: &vad }) {
        Ok(m) => m,
        Err(e) => return fail("bad_model", e),
    };
    models.set_threads(a.threads);
    let langs: Vec<String> = models.langs().iter().map(|s| s.to_string()).collect();
    let wanted: Vec<&str> = if a.lang == "auto" {
        Vec::new() // empty = every language of the model; the recognizer picks per piece
    } else if langs.contains(&a.lang) {
        vec![a.lang.as_str()]
    } else {
        return fail("bad_language", &format!("the model does not know {}", a.lang));
    };
    let duration = audio.len() as f32 / SAMPLE_RATE as f32;
    let list = langs.iter().map(|l| json_str(l)).collect::<Vec<_>>().join(",");
    emit(&format!("{{\"type\":\"ready\",\"langs\":[{list}],\"duration\":{duration:.3},\"load_s\":{:.3}}}", t0.elapsed().as_secs_f64()));

    let started = Instant::now();
    let (mut n_seg, mut n_words) = (0usize, 0usize);
    let mut job = tinyasr::Transcription::new(&models, &audio, &wanted, a.beam);
    while let Some(words) = job.next() {
        if !words.is_empty() {
            let mut text = String::new();
            let mut items = Vec::with_capacity(words.len());
            for (i, w) in words.iter().enumerate() {
                if i > 0 && !w.join {
                    text.push(' ');
                }
                text.push_str(&w.text);
                items.push(format!("{{\"s\":{:.3},\"e\":{:.3},\"t\":{},\"j\":{}}}", w.start, w.end, json_str(&w.text), w.join));
            }
            let (start, end) = (words[0].start, words[words.len() - 1].end);
            emit(&format!(
                "{{\"type\":\"segment\",\"lang\":{},\"start\":{start:.3},\"end\":{end:.3},\"text\":{},\"words\":[{}]}}",
                json_str(job.lang()),
                json_str(&text),
                items.join(",")
            ));
            n_seg += 1;
            n_words += words.len();
        }
        emit(&format!("{{\"type\":\"progress\",\"position\":{:.3},\"duration\":{duration:.3}}}", job.position()));
    }
    emit(&format!("{{\"type\":\"done\",\"segments\":{n_seg},\"words\":{n_words},\"elapsed_s\":{:.3}}}", started.elapsed().as_secs_f64()));
    ExitCode::SUCCESS
}

fn main() -> ExitCode {
    match parse_args() {
        Ok(Command::Cpu) => {
            emit(&cpu_report());
            ExitCode::SUCCESS
        }
        Ok(Command::Run(a)) => run(a),
        Err(e) => fail("bad_arguments", &e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn wav(rate: u32, channels: u16, tag: u16, bits: u16, data: &[u8]) -> Vec<u8> {
        let mut v = b"RIFF".to_vec();
        v.extend((36 + data.len() as u32).to_le_bytes());
        v.extend(b"WAVEfmt ");
        v.extend(16u32.to_le_bytes());
        v.extend(tag.to_le_bytes());
        v.extend(channels.to_le_bytes());
        v.extend(rate.to_le_bytes());
        v.extend((rate * u32::from(channels) * u32::from(bits) / 8).to_le_bytes());
        v.extend((channels * bits / 8).to_le_bytes());
        v.extend(bits.to_le_bytes());
        v.extend(b"data");
        v.extend((data.len() as u32).to_le_bytes());
        v.extend(data);
        v
    }

    #[test]
    fn reads_pcm16_mono() {
        let s = parse_wav(&wav(16000, 1, 1, 16, &[0, 0, 0, 64, 0, 192])).unwrap();
        assert_eq!(s, vec![0.0, 0.5, -0.5]);
    }

    #[test]
    fn reads_float32_mono() {
        let s = parse_wav(&wav(16000, 1, 3, 32, &0.25f32.to_le_bytes())).unwrap();
        assert_eq!(s, vec![0.25]);
    }

    #[test]
    fn streamed_wav_with_unknown_size_is_clamped() {
        let mut w = wav(16000, 1, 1, 16, &[0, 64]);
        let n = w.len();
        w[n - 6..n - 2].copy_from_slice(&u32::MAX.to_le_bytes());
        assert_eq!(parse_wav(&w).unwrap().len(), 1);
    }

    #[test]
    fn refuses_wrong_rate_channels_and_garbage() {
        assert!(parse_wav(&wav(44100, 1, 1, 16, &[0, 0])).is_err());
        assert!(parse_wav(&wav(16000, 2, 1, 16, &[0, 0, 0, 0])).is_err());
        assert!(parse_wav(&wav(16000, 1, 1, 8, &[0])).is_err());
        assert!(parse_wav(b"not a wav at all").is_err());
        assert!(parse_wav(b"").is_err());
    }

    #[test]
    fn json_strings_are_escaped() {
        assert_eq!(json_str("a\"b\\c\n\u{1}"), "\"a\\\"b\\\\c\\n\\u0001\"");
        assert_eq!(json_str("سلام"), "\"سلام\"");
    }

    #[test]
    fn cpu_report_is_json() {
        assert!(cpu_report().starts_with("{\"type\":\"cpu\""));
    }
}
