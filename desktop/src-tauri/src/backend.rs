//! The Pisheyar engine (the frozen Python sidecar): start it on a free loopback port with a per-launch token,
//! wait until it is healthy, stop it again.

use sha2::{Digest, Sha256};
use std::fs::{self, File};
use std::io;
use std::net::{Ipv4Addr, TcpListener};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

/// A cold start of a frozen Python app can be slow (antivirus scans, first import of the speech libraries).
const HEALTH_TIMEOUT: Duration = Duration::from_secs(120);
const HEALTH_POLL: Duration = Duration::from_millis(250);
const HTTP_TIMEOUT: Duration = Duration::from_secs(2);
/// How long the engine gets to finish running jobs and close its database after a stop request.
const STOP_GRACE: Duration = Duration::from_secs(8);
/// The port is picked, released and handed to the engine; another program may grab it in between (or Windows may have
/// reserved it for Hyper-V/WSL). Each failed attempt uses a new port, a bounded number of times.
const PORT_ATTEMPTS: u32 = 6;
/// Any other early exit of the engine: a new port rarely helps, so only a short retry.
const START_ATTEMPTS: u32 = 3;
/// How many random ports are tried while picking one that was not used by an earlier attempt.
const PICK_TRIES: u32 = 20;
/// Once the engine's own log says it is serving, this long without an answer on loopback means something blocks the connection.
const BLOCKED_AFTER_READY: Duration = Duration::from_secs(20);
const TOKEN_HEADER: &str = "x-pardeh-token";
/// Exit code of an engine that found the data folder locked by another engine (backend/pardeh/instance.py).
const EXIT_ALREADY_RUNNING: i32 = 73;
/// Exit code of an engine that could not bind its port (backend/pardeh/netbind.py).
const EXIT_PORT_UNAVAILABLE: i32 = 74;
/// What uvicorn logs once the server accepts connections.
const READY_MARKER: &str = "Application startup complete";

#[derive(Debug, thiserror::Error)]
pub enum BackendError {
    #[error("The Pisheyar engine was not found at {0}. Reinstall Pisheyar.")]
    Missing(PathBuf),
    #[error("Could not prepare the log folder {path}: {source}")]
    LogDir { path: PathBuf, source: io::Error },
    #[error("Could not start the Pisheyar engine: {0}")]
    Spawn(io::Error),
    #[error("The Pisheyar engine stopped while starting ({0}).")]
    ExitedEarly(String),
    #[error("Another Pisheyar engine already uses this data folder (for example one started by an AI agent connection). Close it from the task manager, then try again.")]
    AlreadyRunning,
    #[error("The Pisheyar engine did not become ready within {} seconds.", HEALTH_TIMEOUT.as_secs())]
    Timeout,
    #[error("No free local port is available: {0}")]
    NoPort(io::Error),
    #[error("The Pisheyar engine could not open a local port after {} tries. Another program, or Windows itself (Hyper-V/WSL reserved port ranges), is holding them.", PORT_ATTEMPTS)]
    PortUnavailable,
    #[error("The Pisheyar engine is running but this computer refuses the connection to it.")]
    LoopbackBlocked,
}

impl BackendError {
    /// A stable code for the start-up screen, which explains each cause in Persian and English.
    pub fn code(&self) -> &'static str {
        match self {
            Self::Missing(_) => "missing",
            Self::LogDir { .. } => "log_dir",
            Self::Spawn(_) => "spawn",
            Self::ExitedEarly(_) => "exited",
            Self::AlreadyRunning => "already_running",
            Self::Timeout => "timeout",
            Self::NoPort(_) | Self::PortUnavailable => "port_unavailable",
            Self::LoopbackBlocked => "loopback_blocked",
        }
    }
}

/// Whether a failed start gets another attempt (with a new port). `attempt` is 1 for the first try.
fn should_retry(err: &BackendError, attempt: u32) -> bool {
    match err {
        BackendError::PortUnavailable | BackendError::NoPort(_) => attempt < PORT_ATTEMPTS,
        BackendError::ExitedEarly(_) => attempt < START_ATTEMPTS,
        // A new port cannot help another engine on the data folder, a missing file, a slow start or a blocked loopback.
        _ => false,
    }
}

/// First choice for a start: the stable `preferred` port if it was not tried yet and can be bound now, else a fresh random one.
/// `probe` tells whether a port can be bound at this moment (the engine binds it right after; a lost race is the retry's job).
fn choose_port(
    preferred: Option<u16>,
    tried: &[u16],
    probe: impl Fn(u16) -> bool,
    bind: impl FnMut() -> io::Result<u16>,
) -> io::Result<u16> {
    match preferred {
        Some(port) if !tried.contains(&port) && probe(port) => Ok(port),
        _ => pick_port(bind, tried),
    }
}

/// Range of the saved stable port: above the well-known ports and below the OS's dynamic range (49152+), so an outgoing
/// connection never happens to hold it.
const STABLE_RANGE: std::ops::RangeInclusive<u16> = 20_000..=47_999;
const STABLE_TRIES: u32 = 50;

/// The saved stable port of this user, read from `<dir>/loopback_port`. Picked once (a random free port in `STABLE_RANGE`) and
/// saved atomically when missing or invalid. The file is only a preference: a taken port falls back to another one for that run.
pub fn stable_port(
    dir: &Path,
    probe: impl Fn(u16) -> bool,
    mut random: impl FnMut() -> u16,
) -> Option<u16> {
    let file = dir.join("loopback_port");
    if let Some(port) = fs::read_to_string(&file)
        .ok()
        .and_then(|t| t.trim().parse::<u16>().ok())
        .filter(|p| STABLE_RANGE.contains(p))
    {
        return Some(port);
    }
    let span = u32::from(*STABLE_RANGE.end() - *STABLE_RANGE.start()) + 1;
    let port = (0..STABLE_TRIES)
        .map(|_| *STABLE_RANGE.start() + (u32::from(random()) % span) as u16)
        .find(|p| probe(*p))?;
    fs::create_dir_all(dir).ok()?;
    let tmp = dir.join(format!("loopback_port.{}.tmp", std::process::id()));
    fs::write(&tmp, port.to_string()).ok()?;
    fs::rename(&tmp, &file).ok()?; // atomic: another launch sees either nothing or the whole number
    Some(port)
}

/// The production probe: can this loopback port be bound right now?
pub fn can_bind(port: u16) -> bool {
    TcpListener::bind((Ipv4Addr::LOCALHOST, port)).is_ok()
}

/// A random u16 from the operating system.
pub fn random_u16() -> u16 {
    let mut b = [0u8; 2];
    let _ = getrandom::getrandom(&mut b);
    u16::from_le_bytes(b)
}

/// A random free loopback port that is not in `tried`. `bind` returns the port the operating system gave out.
fn pick_port(mut bind: impl FnMut() -> io::Result<u16>, tried: &[u16]) -> io::Result<u16> {
    let mut last = None;
    for _ in 0..PICK_TRIES {
        match bind() {
            Ok(port) if !tried.contains(&port) => return Ok(port),
            Ok(_) => {}
            Err(err) => last = Some(err),
        }
    }
    Err(last.unwrap_or_else(|| {
        io::Error::other("the operating system kept offering ports that already failed")
    }))
}

pub struct Backend {
    child: Mutex<Child>,
    port: u16,
    token: String,
    log_path: PathBuf,
    stopping: AtomicBool,
}

impl Backend {
    /// Start the engine and block until `/api/health` answers. Retries with a new port if the engine dies early.
    /// `data_dir` is an explicit override; `None` lets the engine use its default folder. Logs go to `logs`.
    pub fn start(
        exe: &Path,
        data_dir: Option<&Path>,
        logs: &Path,
        preferred: Option<u16>,
    ) -> Result<Self, BackendError> {
        if !exe.is_file() {
            return Err(BackendError::Missing(exe.to_path_buf()));
        }
        fs::create_dir_all(logs).map_err(|source| BackendError::LogDir {
            path: logs.to_path_buf(),
            source,
        })?;
        let mut attempt = 1;
        let mut tried: Vec<u16> = Vec::new();
        loop {
            match Self::start_once(exe, data_dir, logs, preferred, &mut tried) {
                Err(err) if should_retry(&err, attempt) => attempt += 1,
                result => return result,
            }
        }
    }

    fn start_once(
        exe: &Path,
        data_dir: Option<&Path>,
        logs: &Path,
        preferred: Option<u16>,
        tried: &mut Vec<u16>,
    ) -> Result<Self, BackendError> {
        let port =
            choose_port(preferred, tried, can_bind, free_port).map_err(BackendError::NoPort)?;
        tried.push(port);
        let token = random_token().map_err(BackendError::Spawn)?;
        let log = open_log(logs).map_err(BackendError::Spawn)?;
        let log_err = log.try_clone().map_err(BackendError::Spawn)?;

        let mut cmd = Command::new(exe);
        cmd.env("OLY_PORT", port.to_string())
            .env("OLY_PORT_PREFERRED", preferred.unwrap_or(port).to_string())
            .env("OLY_TOKEN", &token)
            // Loopback only: the desktop app never opens the engine to the network. OLY_* wins over any stray PARDEH_* variable.
            .env("OLY_HOST", "127.0.0.1")
            .env("OLY_PARENT_PID", std::process::id().to_string())
            .stdin(Stdio::null())
            .stdout(log)
            .stderr(log_err);
        if let Some(dir) = exe.parent() {
            cmd.current_dir(dir);
        }
        if let Some(dir) = data_dir {
            cmd.env("OLY_DATA", dir);
        }
        configure_process(&mut cmd);
        let child = cmd.spawn().map_err(BackendError::Spawn)?;

        let backend = Self {
            child: Mutex::new(child),
            port,
            token,
            log_path: logs.join("backend.log"),
            stopping: AtomicBool::new(false),
        };
        match backend.wait_until_healthy() {
            Ok(()) => Ok(backend),
            Err(err) => {
                backend.stop();
                Err(err)
            }
        }
    }

    fn wait_until_healthy(&self) -> Result<(), BackendError> {
        let agent = http_agent();
        let url = format!("http://127.0.0.1:{}/api/health", self.port);
        let deadline = Instant::now() + HEALTH_TIMEOUT;
        let mut serving_since: Option<Instant> = None;
        while Instant::now() < deadline {
            if let Some(status) = self.exit_status() {
                return Err(match status.code() {
                    Some(EXIT_ALREADY_RUNNING) => BackendError::AlreadyRunning,
                    Some(EXIT_PORT_UNAVAILABLE) => BackendError::PortUnavailable,
                    _ => BackendError::ExitedEarly(describe(status)),
                });
            }
            if self.answers_as_our_engine(&agent, &url) {
                return Ok(());
            }
            // The engine says it serves, yet loopback does not answer: security software (or a proxy driver) blocks it.
            if serving_since.is_none() && log_says_ready(&self.log_path) {
                serving_since = Some(Instant::now());
            }
            if serving_since.is_some_and(|since| since.elapsed() > BLOCKED_AFTER_READY) {
                return Err(BackendError::LoopbackBlocked);
            }
            thread::sleep(HEALTH_POLL);
        }
        Err(BackendError::Timeout)
    }

    /// The port was picked and released before the engine started, so another program may have taken it. Whatever answers must
    /// prove that it knows this launch's token (the token is never sent to it): `proof` = sha256(token ":" challenge) for a fresh
    /// random challenge. A program that merely says "ok" is not our engine, and the token stays with us.
    fn answers_as_our_engine(&self, agent: &ureq::Agent, url: &str) -> bool {
        let Ok(challenge) = random_token() else {
            return false;
        };
        let challenge = &challenge[..32];
        let Ok(resp) = agent.get(&format!("{url}?challenge={challenge}")).call() else {
            return false;
        };
        resp.status() == 200
            && resp
                .into_string()
                .is_ok_and(|body| proof_matches(&self.token, challenge, &body))
    }

    /// True when the engine answers the health check with the proof for this launch's token (same check as at start-up).
    pub fn is_answering(&self) -> bool {
        let url = format!("http://127.0.0.1:{}/api/health", self.port);
        self.answers_as_our_engine(&http_agent(), &url)
    }

    pub fn port(&self) -> u16 {
        self.port
    }

    /// The origin (scheme, host, port) of the engine page, for checking where a command comes from.
    pub fn origin(&self) -> String {
        format!("http://127.0.0.1:{}", self.port)
    }

    /// The page the window opens: it trades the token for an HttpOnly cookie and redirects to the app.
    pub fn launch_url(&self) -> String {
        format!("http://127.0.0.1:{}/__launch?t={}", self.port, self.token)
    }

    /// `Some` once the engine process has ended.
    pub fn exit_status(&self) -> Option<ExitStatus> {
        lock(&self.child).try_wait().ok().flatten()
    }

    pub fn is_stopping(&self) -> bool {
        self.stopping.load(Ordering::SeqCst)
    }

    /// Ask the engine to shut down cleanly, then force it (and anything it started, such as ffmpeg) after a grace period.
    /// Safe to call more than once.
    pub fn stop(&self) {
        self.stopping.store(true, Ordering::SeqCst);
        let url = format!("http://127.0.0.1:{}/api/desktop/shutdown", self.port);
        // Failure here is fine: the process may already be gone, and the forced stop below covers a stuck one.
        let _ = http_agent()
            .post(&url)
            .set(TOKEN_HEADER, &self.token)
            .send_string("");

        let deadline = Instant::now() + STOP_GRACE;
        while self.exit_status().is_none() && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(100));
        }
        let mut child = lock(&self.child);
        kill_process_tree(&mut child);
        let _ = child.wait();
    }
}

/// What a genuine engine answers to `/api/health?challenge=<challenge>`.
pub fn expected_proof(token: &str, challenge: &str) -> String {
    let digest = Sha256::digest(format!("{token}:{challenge}").as_bytes());
    digest.iter().map(|b| format!("{b:02x}")).collect()
}

/// True when the health answer (JSON) carries the right proof for this token and challenge.
pub fn proof_matches(token: &str, challenge: &str, body: &str) -> bool {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .and_then(|v| v.get("proof").and_then(|p| p.as_str()).map(str::to_owned))
        .is_some_and(|p| p == expected_proof(token, challenge))
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

/// True when the engine's log (the last part of it) shows that the server is accepting connections.
fn log_says_ready(path: &Path) -> bool {
    use std::io::{Read, Seek, SeekFrom};
    let Ok(mut file) = File::open(path) else {
        return false;
    };
    let len = file.metadata().map_or(0, |m| m.len());
    let _ = file.seek(SeekFrom::Start(len.saturating_sub(65_536)));
    let mut tail = Vec::new();
    file.read_to_end(&mut tail).is_ok() && String::from_utf8_lossy(&tail).contains(READY_MARKER)
}

fn http_agent() -> ureq::Agent {
    ureq::AgentBuilder::new().timeout(HTTP_TIMEOUT).build()
}

fn free_port() -> io::Result<u16> {
    Ok(TcpListener::bind((Ipv4Addr::LOCALHOST, 0))?
        .local_addr()?
        .port())
}

/// 256 bits from the operating system's random source, hex encoded.
fn random_token() -> io::Result<String> {
    let mut bytes = [0u8; 32];
    getrandom::getrandom(&mut bytes).map_err(io::Error::other)?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

/// `backend.log` for this run; the previous run is kept as `backend.log.1`.
fn open_log(logs: &Path) -> io::Result<File> {
    let current = logs.join("backend.log");
    if current.exists() {
        let _ = fs::rename(&current, logs.join("backend.log.1"));
    }
    File::create(current)
}

fn describe(status: ExitStatus) -> String {
    status.code().map_or_else(
        || "killed by a signal".to_owned(),
        |c| format!("exit code {c}"),
    )
}

#[cfg(windows)]
fn configure_process(cmd: &mut Command) {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
}

#[cfg(unix)]
fn configure_process(cmd: &mut Command) {
    use std::os::unix::process::CommandExt;
    // Own process group, so the whole tree (yt-dlp, ffmpeg, deno) can be stopped together.
    cmd.process_group(0);
}

#[cfg(windows)]
fn kill_process_tree(child: &mut Child) {
    // The job object (see job.rs) reaps grandchildren when the shell exits; here only the engine itself.
    let _ = child.kill();
}

#[cfg(unix)]
fn kill_process_tree(child: &mut Child) {
    // The child is its own group leader (pid == pgid). It has not been reaped yet unless it already exited,
    // in which case killpg only removes stragglers (ESRCH when there are none).
    if let Ok(pgid) = i32::try_from(child.id()) {
        // SAFETY: killpg has no memory-safety preconditions; the group id comes from our own child.
        unsafe {
            libc::killpg(pgid, libc::SIGKILL);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn exited() -> BackendError {
        BackendError::ExitedEarly("exit code 1".into())
    }

    #[test]
    fn port_failures_get_more_attempts_than_other_early_exits() {
        assert!(should_retry(
            &BackendError::PortUnavailable,
            PORT_ATTEMPTS - 1
        ));
        assert!(!should_retry(&BackendError::PortUnavailable, PORT_ATTEMPTS));
        assert!(should_retry(&exited(), START_ATTEMPTS - 1));
        assert!(!should_retry(&exited(), START_ATTEMPTS));
    }

    #[test]
    fn errors_a_new_port_cannot_fix_are_not_retried() {
        for err in [
            BackendError::AlreadyRunning,
            BackendError::Timeout,
            BackendError::LoopbackBlocked,
            BackendError::Missing("x".into()),
        ] {
            assert!(!should_retry(&err, 1), "{err}");
        }
    }

    #[test]
    fn pick_port_skips_ports_that_already_failed_and_stops_trying() {
        let mut offered = vec![5000, 5000, 5001].into_iter();
        assert_eq!(
            pick_port(|| Ok(offered.next().unwrap()), &[5000]).unwrap(),
            5001
        );
        // an operating system that only offers a failed port, or only errors, ends in an error instead of looping
        assert!(pick_port(|| Ok(5000), &[5000]).is_err());
        let mut calls = 0;
        let err = pick_port(
            || {
                calls += 1;
                Err(io::Error::from_raw_os_error(10013))
            },
            &[],
        )
        .unwrap_err();
        assert_eq!((calls, err.raw_os_error()), (PICK_TRIES, Some(10013)));
        // a transient error is skipped when a later try works
        let mut first = true;
        assert_eq!(
            pick_port(
                || if std::mem::take(&mut first) {
                    Err(io::Error::other("busy"))
                } else {
                    Ok(6000)
                },
                &[]
            )
            .unwrap(),
            6000
        );
    }

    #[test]
    fn the_stable_port_is_used_while_it_is_free_and_a_new_one_when_it_is_not() {
        let fresh = || Ok(30_001);
        assert_eq!(
            choose_port(Some(30_000), &[], |_| true, fresh).unwrap(),
            30_000
        );
        assert_eq!(
            choose_port(Some(30_000), &[], |_| false, fresh).unwrap(),
            30_001
        ); // taken or excluded: fall back
        assert_eq!(
            choose_port(Some(30_000), &[30_000], |_| true, fresh).unwrap(),
            30_001
        ); // it already failed this launch
        assert_eq!(choose_port(None, &[], |_| true, fresh).unwrap(), 30_001);
    }

    #[test]
    fn the_stable_port_is_picked_once_saved_and_reused() {
        let dir = std::env::temp_dir().join(format!("oly-port-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let mut n = 0u16;
        let first = stable_port(
            &dir,
            |_| true,
            || {
                n += 7;
                n
            },
        )
        .unwrap();
        assert!(STABLE_RANGE.contains(&first));
        assert_eq!(stable_port(&dir, |_| false, || 1).unwrap(), first); // saved: no new pick, even when it is busy now
        fs::write(dir.join("loopback_port"), "80").unwrap(); // out of range (hand-edited): replaced, not trusted
        assert_ne!(stable_port(&dir, |_| true, || 5).unwrap(), 80);
        fs::write(dir.join("loopback_port"), "garbage").unwrap();
        assert!(stable_port(&dir, |p| p == 20_011, || 11).is_some_and(|p| p == 20_011));
        assert!(stable_port(&dir.join("x"), |_| false, || 1).is_none()); // nothing free: no preference, random ports are used
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn every_error_has_a_code_for_the_start_up_screen() {
        assert_eq!(BackendError::PortUnavailable.code(), "port_unavailable");
        assert_eq!(BackendError::LoopbackBlocked.code(), "loopback_blocked");
        assert_eq!(BackendError::AlreadyRunning.code(), "already_running");
        assert_eq!(exited().code(), "exited");
    }

    #[test]
    fn ready_marker_is_found_in_the_log_tail() {
        let dir = std::env::temp_dir().join(format!("oly-log-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let log = dir.join("backend.log");
        fs::write(
            &log,
            "INFO started\nINFO:     Application startup complete.\n",
        )
        .unwrap();
        assert!(log_says_ready(&log));
        fs::write(&log, "INFO still importing\n").unwrap();
        assert!(!log_says_ready(&log));
        assert!(!log_says_ready(&dir.join("missing.log")));
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn proof_is_sha256_of_token_and_challenge() {
        // sha256("tok:abcd"), computed independently (python hashlib)
        let want = expected_proof("tok", "abcd");
        assert_eq!(
            want,
            "cc5d4f97ca2f6e8c876cc2fc248c4ebbbad53c8cc8b67b34f5dd1d8908a81576"
        );
        assert!(proof_matches(
            "tok",
            "abcd",
            &format!("{{\"status\":\"ok\",\"proof\":\"{want}\"}}")
        ));
    }

    #[test]
    fn an_impostor_without_the_token_is_rejected() {
        assert!(!proof_matches("tok", "abcd", r#"{"status":"ok"}"#));
        assert!(!proof_matches(
            "tok",
            "abcd",
            r#"{"status":"ok","proof":"00"}"#
        ));
        assert!(!proof_matches("tok", "abcd", "not json"));
        let other = expected_proof("other", "abcd");
        assert!(!proof_matches(
            "tok",
            "abcd",
            &format!("{{\"proof\":\"{other}\"}}")
        ));
        assert!(!proof_matches(
            "tok",
            "other-challenge",
            &format!("{{\"proof\":\"{}\"}}", expected_proof("tok", "abcd"))
        ));
    }
}
