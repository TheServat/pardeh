//! Signed self-update: check, download in the background, install on the user's command.
//!
//! The update manifest (`latest.json`) lives in the GitHub Release; the endpoint, the public key and the Windows
//! install mode are in `tauri.conf.json`. The plugin refuses an artifact whose minisign signature does not verify, so
//! an unsigned or tampered update is never installed. The state machine (`update_machine`) owns the rules; this file
//! only connects it to the plugin, the engine and the page.
//!
//! Failure safety: the package is downloaded completely into memory and verified before anything on disk changes.
//! A failed or stalled download therefore leaves the installed version untouched, and a failed install restarts the
//! engine that was stopped for it.

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager, State, Webview};
use tauri_plugin_updater::{Update, UpdaterExt};

use crate::app;
use crate::update_machine::{FailKind, Failure, Machine, Snapshot, Stage, UpdateInfo};

const CHECK_TIMEOUT: Duration = Duration::from_secs(20);
/// A download that makes no progress for this long is abandoned (a dead connection never completes by itself).
const STALL_TIMEOUT: Duration = Duration::from_secs(90);
const WATCHDOG_TICK: Duration = Duration::from_secs(10);
const PROGRESS_STEP: u64 = 64 * 1024;
const NOTES_MAX_CHARS: usize = 4000;

/// The found update and, once downloaded and verified, its package held in memory until the user restarts.
struct Pending {
    update: Update,
    bytes: Option<Vec<u8>>,
}

#[derive(Default)]
pub struct UpdateState {
    machine: Mutex<Machine>,
    pending: Mutex<Option<Pending>>,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

impl UpdateState {
    fn snapshot(&self) -> Snapshot {
        lock(&self.machine).snapshot()
    }
}

fn classify(err: &tauri_plugin_updater::Error) -> FailKind {
    use tauri_plugin_updater::Error;
    match err {
        Error::Reqwest(e) if e.is_connect() || e.is_timeout() || e.is_request() => {
            FailKind::Offline
        }
        Error::Minisign(_) | Error::SignatureUtf8(_) => FailKind::Signature,
        _ => FailKind::Other,
    }
}

fn failure(stage: Stage, err: &tauri_plugin_updater::Error) -> Failure {
    Failure {
        stage,
        kind: classify(err),
        message: err.to_string(),
    }
}

fn info_of(update: &Update) -> UpdateInfo {
    UpdateInfo {
        version: update.version.clone(),
        notes: update
            .body
            .clone()
            .unwrap_or_default()
            .chars()
            .take(NOTES_MAX_CHARS)
            .collect(),
        date: update.date.map(|d| d.to_string()),
    }
}

/// Check once. Single flight: while a check or download runs, this just returns the current state.
pub async fn check(app: &AppHandle) -> Snapshot {
    let state = app.state::<UpdateState>();
    let Some(generation) = lock(&state.machine).begin_check() else {
        return state.snapshot();
    };
    let outcome = tokio::time::timeout(CHECK_TIMEOUT, async {
        let app_for_exit = app.clone();
        let updater = app
            .updater_builder()
            // On Windows the plugin ends this process right after starting the installer; the engine goes first.
            .on_before_exit(move || app::stop_backend(&app_for_exit))
            .build()?;
        updater.check().await
    })
    .await;
    let result = match outcome {
        Ok(Ok(found)) => Ok(found),
        Ok(Err(err)) => Err(failure(Stage::Check, &err)),
        Err(_) => Err(Failure {
            stage: Stage::Check,
            kind: FailKind::Offline,
            message: "the update server did not answer".into(),
        }),
    };
    let found = result.as_ref().ok().cloned().flatten();
    let applied =
        lock(&state.machine).finish_check(generation, result.map(|f| f.as_ref().map(info_of)));
    if applied {
        // A stale result is dropped together with its package.
        *lock(&state.pending) = found.map(|update| Pending {
            update,
            bytes: None,
        });
    }
    state.snapshot()
}

/// Start the background download (returns at once; the page watches the state). Single flight.
pub fn start_download(app: &AppHandle) -> Snapshot {
    let state = app.state::<UpdateState>();
    let started = lock(&state.machine).begin_download();
    if let Some((generation, _)) = started {
        let app = app.clone();
        tauri::async_runtime::spawn(async move { run_download(&app, generation).await });
    }
    state.snapshot()
}

async fn run_download(app: &AppHandle, generation: u64) {
    let state = app.state::<UpdateState>();
    let Some(update) = lock(&state.pending).as_ref().map(|p| p.update.clone()) else {
        let message = "the update is no longer available".to_string();
        let err = Failure {
            stage: Stage::Download,
            kind: FailKind::Other,
            message,
        };
        lock(&state.machine).finish_download(generation, Err(err));
        return;
    };
    let last_progress = Arc::new(AtomicU64::new(0));
    let started = Instant::now();
    let mut received: u64 = 0;
    let mut reported: u64 = 0;
    let on_chunk_app = app.clone();
    let on_chunk_progress = Arc::clone(&last_progress);
    let download = tokio::spawn(async move {
        update
            .download(
                move |chunk, total| {
                    received += chunk as u64;
                    on_chunk_progress
                        .store(started.elapsed().as_millis() as u64, Ordering::Relaxed);
                    if received - reported >= PROGRESS_STEP || total.is_some_and(|t| received >= t)
                    {
                        reported = received;
                        let state = on_chunk_app.state::<UpdateState>();
                        lock(&state.machine).progress(generation, received, total);
                    }
                },
                || {},
            )
            .await
    });
    // Watchdog: abandon a download that stopped receiving data.
    let abort = download.abort_handle();
    let watchdog = tokio::spawn(async move {
        loop {
            tokio::time::sleep(WATCHDOG_TICK).await;
            if abort.is_finished() {
                return;
            }
            let idle = (started.elapsed().as_millis() as u64)
                .saturating_sub(last_progress.load(Ordering::Relaxed));
            if idle > STALL_TIMEOUT.as_millis() as u64 {
                abort.abort();
                return;
            }
        }
    });
    let outcome = download.await;
    watchdog.abort();
    let result = match outcome {
        Ok(Ok(bytes)) => Ok(bytes),
        Ok(Err(err)) => Err(failure(Stage::Download, &err)),
        Err(_) => Err(Failure {
            stage: Stage::Download,
            kind: FailKind::Offline,
            message: "the download stalled".into(),
        }),
    };
    let (bytes, status) = match result {
        Ok(bytes) => (Some(bytes), Ok(())),
        Err(err) => (None, Err(err)),
    };
    // Machine lock held over the hand-over: a stale run (generation mismatch) leaves no bytes behind.
    let mut machine = lock(&state.machine);
    if machine.finish_download(generation, status) {
        if let (Some(bytes), Some(pending)) = (bytes, lock(&state.pending).as_mut()) {
            pending.bytes = Some(bytes);
        }
    }
}

/// Stop the engine, install, restart. The page asks the user first when jobs or playback are running.
pub fn install(app: &AppHandle) -> Snapshot {
    let state = app.state::<UpdateState>();
    if lock(&state.machine).begin_install().is_none() {
        return state.snapshot(); // not ready, or a second click: nothing to do
    }
    let held = lock(&state.pending)
        .as_ref()
        .and_then(|p| p.bytes.clone().map(|b| (p.update.clone(), b)));
    let Some((update, bytes)) = held else {
        let message = "the downloaded update is gone; download it again".to_string();
        lock(&state.machine).fail_install(Failure {
            stage: Stage::Install,
            kind: FailKind::Other,
            message,
        });
        return state.snapshot();
    };
    // The engine's files must not be in use while the installer replaces them.
    app::stop_backend(app);
    match update.install(bytes) {
        // Windows: the plugin has already started the installer and ends this process. Elsewhere: relaunch.
        Ok(()) => app.restart(),
        Err(err) => {
            lock(&state.machine).fail_install(failure(Stage::Install, &err));
            app::resume_backend(app); // keep the current version working
            state.snapshot()
        }
    }
}

#[tauri::command]
pub fn update_state(
    app: AppHandle,
    webview: Webview,
    state: State<'_, UpdateState>,
) -> Result<Snapshot, String> {
    app::require_engine_page(&app, &webview)?;
    Ok(state.snapshot())
}

#[tauri::command]
pub async fn update_check(app: AppHandle, webview: Webview) -> Result<Snapshot, String> {
    app::require_engine_page(&app, &webview)?;
    Ok(check(&app).await)
}

#[tauri::command]
pub fn update_download(app: AppHandle, webview: Webview) -> Result<Snapshot, String> {
    app::require_engine_page(&app, &webview)?;
    Ok(start_download(&app))
}

#[tauri::command]
pub async fn update_install(app: AppHandle, webview: Webview) -> Result<Snapshot, String> {
    app::require_engine_page(&app, &webview)?;
    // Blocking work (engine shutdown, installer start) must not sit on the async runtime threads.
    let worker = app.clone();
    Ok(
        tauri::async_runtime::spawn_blocking(move || install(&worker))
            .await
            .unwrap_or_else(|_| app.state::<UpdateState>().snapshot()),
    )
}
