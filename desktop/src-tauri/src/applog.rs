//! The desktop shell's own log (`desktop.log` next to the engine's `backend.log`): engine start, exit and restart, navigation
//! and web view failures. The engine log stops without a trace when the engine is killed from outside, so the shell has to
//! record what it saw. Size-rotated (`desktop.log` -> `.1` -> `.2`), never fails the caller, and a log that cannot be written
//! falls back to stderr.

use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock, PoisonError};
use std::time::{SystemTime, UNIX_EPOCH};

const FILE_NAME: &str = "desktop.log";
/// A file at least this big is rotated before the next line is written.
const MAX_BYTES: u64 = 512 * 1024;
/// Rotated files kept next to the current one (`desktop.log.1` is the newest).
const KEEP: u32 = 2;

struct Sink {
    dir: PathBuf,
    file: Option<File>,
    written: u64,
}

static SINK: OnceLock<Mutex<Sink>> = OnceLock::new();

/// Start logging into `dir` (created when missing). Later calls are ignored: one log per process.
pub fn init(dir: &Path) {
    let _ = fs::create_dir_all(dir);
    let mut sink = Sink {
        dir: dir.to_path_buf(),
        file: None,
        written: 0,
    };
    sink.open();
    let _ = SINK.set(Mutex::new(sink));
}

/// Record one event. Safe from any thread; a log failure never reaches the caller.
pub fn log(message: &str) {
    let line = format!("{} {}\n", timestamp(SystemTime::now()), message.trim_end());
    match SINK.get() {
        Some(sink) => sink
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .write(&line),
        None => eprint!("{line}"), // before `init`
    }
}

/// `log` with `format!` arguments.
#[macro_export]
macro_rules! dlog {
    ($($arg:tt)*) => { $crate::applog::log(&format!($($arg)*)) };
}

impl Sink {
    fn open(&mut self) {
        let path = self.dir.join(FILE_NAME);
        self.written = fs::metadata(&path).map_or(0, |m| m.len());
        self.file = OpenOptions::new().create(true).append(true).open(path).ok();
    }

    fn write(&mut self, line: &str) {
        if self.written >= MAX_BYTES {
            self.file = None; // Windows cannot rename an open file
            rotate(&self.dir);
            self.open();
        }
        match self.file.as_mut().map(|f| f.write_all(line.as_bytes())) {
            Some(Ok(())) => self.written += line.len() as u64,
            _ => eprint!("{line}"),
        }
    }
}

/// `desktop.log.(KEEP-1)` is dropped, the others move up by one, the current file becomes `.1`.
fn rotate(dir: &Path) {
    let name = |n: u32| {
        dir.join(if n == 0 {
            FILE_NAME.to_owned()
        } else {
            format!("{FILE_NAME}.{n}")
        })
    };
    let _ = fs::remove_file(name(KEEP));
    for n in (0..KEEP).rev() {
        let _ = fs::rename(name(n), name(n + 1));
    }
}

/// `2026-12-15T10:17:29Z` (UTC; the log is for diagnosis and is compared with the engine log's own clock by hand).
fn timestamp(now: SystemTime) -> String {
    let secs = now.duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let (days, rem) = (secs / 86_400, secs % 86_400);
    // Civil-from-days (Howard Hinnant): days since 1970-01-01 to a proleptic Gregorian date.
    let z = days as i64 + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        rem / 3600,
        rem % 3600 / 60,
        rem % 60
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn timestamps_are_utc_iso() {
        assert_eq!(timestamp(UNIX_EPOCH), "1970-01-01T00:00:00Z");
        assert_eq!(
            timestamp(UNIX_EPOCH + Duration::from_secs(1_781_518_649)),
            "2026-06-15T10:17:29Z"
        );
        assert_eq!(
            timestamp(UNIX_EPOCH + Duration::from_secs(1_709_164_800)),
            "2024-02-29T00:00:00Z"
        ); // leap day
    }

    #[test]
    fn a_full_log_rotates_and_keeps_a_bounded_number_of_files() {
        let dir = std::env::temp_dir().join(format!("oly-applog-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let mut sink = Sink {
            dir: dir.clone(),
            file: None,
            written: 0,
        };
        sink.open();
        let big = "x".repeat(MAX_BYTES as usize);
        for round in 0..5 {
            sink.write(&format!("{round} {big}\n")); // each write fills the file, so the next one rotates
        }
        sink.write("last\n");
        let names: Vec<String> = fs::read_dir(&dir)
            .unwrap()
            .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
            .collect();
        assert_eq!(names.len(), 3, "{names:?}"); // current + KEEP rotated, never more
        assert_eq!(fs::read_to_string(dir.join(FILE_NAME)).unwrap(), "last\n");
        assert!(fs::read_to_string(dir.join("desktop.log.1"))
            .unwrap()
            .starts_with("4 "));
        let _ = fs::remove_dir_all(&dir);
    }
}
