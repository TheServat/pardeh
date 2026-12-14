//! The Oly engine (the frozen Python sidecar): start it on a free loopback port with a per-launch token,
//! wait until it is healthy, stop it again.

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
/// The port is picked, released and handed to the engine; another program may grab it in between.
const START_ATTEMPTS: u32 = 3;
const TOKEN_HEADER: &str = "x-pardeh-token";

#[derive(Debug, thiserror::Error)]
pub enum BackendError {
    #[error("The Oly engine was not found at {0}. Reinstall Oly.")]
    Missing(PathBuf),
    #[error("Could not prepare the log folder {path}: {source}")]
    LogDir { path: PathBuf, source: io::Error },
    #[error("Could not start the Oly engine: {0}")]
    Spawn(io::Error),
    #[error("The Oly engine stopped while starting ({0}).")]
    ExitedEarly(String),
    #[error("The Oly engine did not become ready within {} seconds.", HEALTH_TIMEOUT.as_secs())]
    Timeout,
    #[error("No free local port is available: {0}")]
    NoPort(io::Error),
}

pub struct Backend {
    child: Mutex<Child>,
    port: u16,
    token: String,
    stopping: AtomicBool,
}

impl Backend {
    /// Start the engine and block until `/api/health` answers. Retries with a new port if the engine dies early.
    /// `data_dir` is an explicit override; `None` lets the engine use its default folder. Logs go to `logs`.
    pub fn start(exe: &Path, data_dir: Option<&Path>, logs: &Path) -> Result<Self, BackendError> {
        if !exe.is_file() {
            return Err(BackendError::Missing(exe.to_path_buf()));
        }
        fs::create_dir_all(logs).map_err(|source| BackendError::LogDir {
            path: logs.to_path_buf(),
            source,
        })?;
        let mut attempt = 1;
        loop {
            match Self::start_once(exe, data_dir, logs) {
                Err(BackendError::ExitedEarly(_)) if attempt < START_ATTEMPTS => attempt += 1,
                result => return result,
            }
        }
    }

    fn start_once(exe: &Path, data_dir: Option<&Path>, logs: &Path) -> Result<Self, BackendError> {
        let port = free_port().map_err(BackendError::NoPort)?;
        let token = random_token().map_err(BackendError::Spawn)?;
        let log = open_log(logs).map_err(BackendError::Spawn)?;
        let log_err = log.try_clone().map_err(BackendError::Spawn)?;

        let mut cmd = Command::new(exe);
        cmd.env("OLY_PORT", port.to_string())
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
        while Instant::now() < deadline {
            if let Some(status) = self.exit_status() {
                return Err(BackendError::ExitedEarly(describe(status)));
            }
            if agent.get(&url).call().is_ok_and(|r| r.status() == 200) {
                return Ok(());
            }
            thread::sleep(HEALTH_POLL);
        }
        Err(BackendError::Timeout)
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

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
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
