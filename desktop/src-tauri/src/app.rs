//! Application wiring: window, start-up state machine, commands for the start-up screen, shutdown.

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, RunEvent, Url, Webview, WebviewWindow, WindowEvent};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_window_state::{AppHandleExt, StateFlags};

use crate::backend::{Backend, BackendError};
use crate::speech::{self, Speaker};
use crate::updater::{self, UpdateState};
use crate::watchdog::{self, Decision, RestartLog};
use crate::{applog, data_dir, dlog, firewall, job, tray};

pub const MAIN_WINDOW: &str = "main";
const STATUS_EVENT: &str = "backend-status";

/// What the start-up screen shows.
#[derive(Clone, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum Status {
    Starting,
    Ready,
    Failed { message: String, code: &'static str },
}

pub struct AppState {
    status: Mutex<Status>,
    backend: Mutex<Option<Arc<Backend>>>,
    /// URL of the bundled start-up screen, to come back to when the engine fails.
    splash: Url,
    logs_dir: Mutex<Option<PathBuf>>,
    quitting: AtomicBool,
    /// Bumped by every launch and every stop. A supervisor or a late engine start that finds a different number than the
    /// one it began with has been superseded (quit, update, retry) and must stand down without touching anything.
    epoch: AtomicU64,
    /// Closing the window hides it to the tray; without a tray it must quit instead or the app is unreachable.
    pub tray_available: AtomicBool,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

/// True when `url` belongs to `origin` (scheme, host and port, as `http://127.0.0.1:1234`).
fn url_in_origin(url: &Url, origin: &str) -> bool {
    url.origin().ascii_serialization() == origin
}

/// Commands that reach the system (speech, updater) answer only the page of the engine this app started. The capability
/// file can only say "any loopback port" (the port is random per launch), so another local web server that somehow got
/// into the window would otherwise be able to call them; here the caller's page must be the current engine's origin.
pub fn require_engine_page(app: &AppHandle, webview: &Webview) -> Result<(), String> {
    let origin = lock(&app.state::<AppState>().backend)
        .as_ref()
        .map(|b| b.origin());
    let url = webview.url().map_err(|e| e.to_string())?;
    match origin {
        Some(origin) if url_in_origin(&url, &origin) => Ok(()),
        _ => Err("untrusted_page".to_owned()),
    }
}

pub fn run() {
    job::kill_children_on_exit();

    let builder = tauri::Builder::default()
        // A second launch only brings the existing window forward.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            show_main(app)
        }))
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_opener::init())
        // Native folder picker for the library folders in Settings (capability: dialog:allow-open only).
        .plugin(tauri_plugin_dialog::init());

    builder
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            backend_status,
            retry_backend,
            open_logs,
            app_version,
            updater::update_state,
            updater::update_check,
            updater::update_download,
            updater::update_install,
            firewall::commands::lan_firewall_check,
            firewall::commands::lan_firewall_fix,
            firewall::commands::open_network_settings,
            speech::tts_status,
            speech::tts_voices,
            speech::tts_speak,
            speech::tts_stop
        ])
        .on_page_load(|webview, payload| {
            // Which page the window is on is the first question after "the window went blank".
            dlog!("page {:?}: {}", payload.event(), payload.url());
            let _ = webview;
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let app = window.app_handle();
                if app
                    .state::<AppState>()
                    .tray_available
                    .load(Ordering::SeqCst)
                {
                    api.prevent_close();
                    // The plugin saves on exit; save now too so a crash while hidden keeps the geometry.
                    let _ = app.save_window_state(StateFlags::all());
                    let _ = window.hide();
                }
            }
        })
        .setup(|app| {
            let window = app
                .get_webview_window(MAIN_WINDOW)
                .ok_or("main window is missing")?;
            app.manage(UpdateState::default());
            app.manage(Speaker::detect());
            app.manage(Arc::new(firewall::FirewallService::new(
                firewall::system_backend(),
            )));
            app.manage(AppState {
                status: Mutex::new(Status::Starting),
                backend: Mutex::new(None),
                splash: window.url()?,
                logs_dir: Mutex::new(None),
                quitting: AtomicBool::new(false),
                epoch: AtomicU64::new(0),
                tray_available: AtomicBool::new(false),
            });
            applog::init(&logs_dir(app.handle()));
            dlog!("desktop {} starting", app.package_info().version);
            #[cfg(windows)]
            crate::webview_guard::install(&window);
            match tray::create(app.handle()) {
                Ok(()) => app
                    .state::<AppState>()
                    .tray_available
                    .store(true, Ordering::SeqCst),
                Err(err) => dlog!("tray icon unavailable: {err}"),
            }
            spawn_launch(app.handle().clone());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build the Pisheyar desktop app")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                stop_backend(app);
            }
        });
}

/// Start the engine on a worker thread; the window shows the start-up screen meanwhile.
fn spawn_launch(app: AppHandle) {
    thread::spawn(move || launch(&app));
}

fn launch(app: &AppHandle) {
    let state = app.state::<AppState>();
    set_status(app, Status::Starting);
    // A new epoch retires any supervisor or late start of an earlier launch.
    let epoch = state.epoch.fetch_add(1, Ordering::SeqCst) + 1;
    match start_engine(app, epoch) {
        Ok(Some(backend)) => {
            dlog!("engine started on port {}", backend.port());
            set_status(app, Status::Ready);
            navigate_to(app, backend.launch_url().parse().ok());
            supervise(app, backend, epoch);
        }
        Ok(None) => dlog!("engine start superseded (quit or update); stopped it"),
        Err(err) => {
            dlog!("engine start failed: {err}");
            set_status(
                app,
                Status::Failed {
                    message: err.to_string(),
                    code: err.code(),
                },
            );
        }
    }
}

/// Start the engine and register it as the current one, unless `epoch` was superseded while it started (then it is
/// stopped and `None` is returned, so a late start after Quit or an update never leaves an orphan engine).
fn start_engine(app: &AppHandle, epoch: u64) -> Result<Option<Arc<Backend>>, BackendError> {
    let state = app.state::<AppState>();
    let logs = logs_dir(app);
    *lock(&state.logs_dir) = Some(logs.clone());
    let data = data_dir::override_dir(app);
    // A stable loopback port (saved once per user) keeps what pairs with the engine, such as the browser extension, working
    // across restarts. It is only a preference: a taken or excluded port falls back to another one for that run.
    let preferred = app.path().app_config_dir().ok().and_then(|dir| {
        crate::backend::stable_port(&dir, crate::backend::can_bind, crate::backend::random_u16)
    });
    let exe =
        backend_exe(app).ok_or_else(|| BackendError::Missing(PathBuf::from("pardeh-backend")))?;
    let backend = Arc::new(Backend::start(&exe, data.as_deref(), &logs, preferred)?);
    // Check and register under one lock: `stop_backend` bumps the epoch before it takes the registered engine, so either
    // it sees this engine (and stops it) or this check sees the new epoch.
    let mut slot = lock(&state.backend);
    if superseded(&state, epoch) {
        drop(slot);
        backend.stop();
        return Ok(None);
    }
    *slot = Some(Arc::clone(&backend));
    Ok(Some(backend))
}

fn superseded(state: &AppState, epoch: u64) -> bool {
    state.quitting.load(Ordering::SeqCst) || state.epoch.load(Ordering::SeqCst) != epoch
}

/// Why the supervisor gave up on the running engine.
enum Failure {
    Exited(String),
    Hung,
}

/// Watch the engine while the app runs. A confirmed exit, or an engine that is alive but has not answered for minutes,
/// is recovered by restarting it on the same port within a bounded budget; past the budget the start-up screen shows the
/// failed state. This is the only thread that restarts an engine of this epoch, so restarts cannot overlap (single flight).
fn supervise(app: &AppHandle, mut backend: Arc<Backend>, epoch: u64) {
    let mut budget = RestartLog::default();
    let mut last_ok = Instant::now();
    let mut last_probe = Instant::now();
    loop {
        let slept_from = Instant::now();
        thread::sleep(watchdog::POLL);
        let state = app.state::<AppState>();
        if superseded(&state, epoch) || backend.is_stopping() {
            return;
        }
        let now = Instant::now();
        if watchdog::was_suspended(watchdog::POLL, now - slept_from) {
            // The computer slept: late answers are not the engine's fault.
            dlog!(
                "resume from suspend detected ({}s gap)",
                (now - slept_from).as_secs()
            );
            last_ok = now;
            last_probe = now;
        }
        let failure = if let Some(status) = backend.exit_status() {
            Some(Failure::Exited(status.to_string()))
        } else if now - last_probe >= watchdog::PROBE_EVERY {
            last_probe = now;
            if backend.is_answering() {
                last_ok = now;
                None
            } else {
                dlog!(
                    "engine health probe unanswered for {}s",
                    (now - last_ok).as_secs()
                );
                watchdog::is_hung(last_ok, now).then_some(Failure::Hung)
            }
        } else {
            None
        };
        let Some(failure) = failure else { continue };
        match recover(app, epoch, &backend, failure, &mut budget) {
            Some(next) => {
                backend = next;
                last_ok = Instant::now();
                last_probe = Instant::now();
            }
            None => return,
        }
    }
}

/// Replace a failed engine. Returns the new engine, or `None` when the budget is used up (error screen shown) or the app
/// is quitting / updating.
fn recover(
    app: &AppHandle,
    epoch: u64,
    failed: &Arc<Backend>,
    mut failure: Failure,
    budget: &mut RestartLog,
) -> Option<Arc<Backend>> {
    let state = app.state::<AppState>();
    let failed = Arc::clone(failed);
    loop {
        match &failure {
            Failure::Exited(status) => dlog!(
                "engine exited unexpectedly ({status}); port {}",
                failed.port()
            ),
            Failure::Hung => dlog!(
                "engine alive but unresponsive; stopping it (port {})",
                failed.port()
            ),
        }
        {
            // Deregister only our own failed engine: a newer launch may already own the slot.
            let mut slot = lock(&state.backend);
            if slot.as_ref().is_some_and(|b| Arc::ptr_eq(b, &failed)) {
                *slot = None;
            }
        }
        failed.stop(); // a hung engine is killed here; for an exited one it reaps stragglers (ffmpeg, yt-dlp)
        if superseded(&state, epoch) {
            return None;
        }
        match budget.on_failure(Instant::now()) {
            Decision::GiveUp => {
                let message = match failure {
                    Failure::Exited(status) => format!("The Pisheyar engine stopped unexpectedly ({status}) and could not be restarted automatically."),
                    Failure::Hung => "The Pisheyar engine stopped responding and could not be restarted automatically.".to_owned(),
                };
                dlog!("giving up on the engine: {message}");
                set_status(
                    app,
                    Status::Failed {
                        message,
                        code: "stopped",
                    },
                );
                navigate_to(app, Some(state.splash.clone()));
                show_main(app);
                return None;
            }
            Decision::Restart(delay) => {
                dlog!("restarting the engine in {}s", delay.as_secs());
                set_status(app, Status::Starting);
                navigate_to(app, Some(state.splash.clone()));
                if !sleep_unless_superseded(&state, epoch, delay) {
                    return None;
                }
                match start_engine(app, epoch) {
                    Ok(Some(next)) => {
                        dlog!("engine restarted on port {}", next.port());
                        set_status(app, Status::Ready);
                        navigate_to(app, next.launch_url().parse().ok());
                        return Some(next);
                    }
                    Ok(None) => {
                        dlog!("engine restart superseded (quit or update); stopped it");
                        return None;
                    }
                    Err(err) => {
                        dlog!("engine restart failed: {err}");
                        failure = Failure::Exited(err.to_string());
                    }
                }
            }
        }
    }
}

/// Sleep `total` in short slices; false when the epoch changed or the app is quitting meanwhile.
fn sleep_unless_superseded(state: &AppState, epoch: u64, total: Duration) -> bool {
    let end = Instant::now() + total;
    while Instant::now() < end {
        if superseded(state, epoch) {
            return false;
        }
        thread::sleep(Duration::from_millis(100));
    }
    !superseded(state, epoch)
}

fn set_status(app: &AppHandle, status: Status) {
    *lock(&app.state::<AppState>().status) = status.clone();
    let _ = app.emit(STATUS_EVENT, status);
}

fn navigate_to(app: &AppHandle, url: Option<Url>) {
    if let (Some(url), Some(window)) = (url, app.get_webview_window(MAIN_WINDOW)) {
        match window.navigate(url.clone()) {
            Ok(()) => dlog!("navigate to {}", url.origin().ascii_serialization()),
            Err(err) => dlog!(
                "navigation to {} failed: {err}",
                url.origin().ascii_serialization()
            ),
        }
    }
}

pub fn show_main(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(MAIN_WINDOW) {
        show(&window);
    }
}

fn show(window: &WebviewWindow) {
    let _ = window.show();
    let _ = window.unminimize();
    let _ = window.set_focus();
}

/// Quit for real: stop the engine first, then exit.
pub fn quit(app: &AppHandle) {
    app.state::<AppState>()
        .quitting
        .store(true, Ordering::SeqCst);
    app.exit(0);
}

/// Stop the engine (idempotent). Also used before an update replaces its files.
pub fn stop_backend(app: &AppHandle) {
    let state = app.state::<AppState>();
    state.quitting.store(true, Ordering::SeqCst);
    state.epoch.fetch_add(1, Ordering::SeqCst); // retire supervisors and in-flight starts before taking the engine
    let backend = lock(&state.backend).take();
    if let Some(backend) = backend {
        backend.stop();
    }
}

/// Undo `stop_backend` after an update that did not install: the current version keeps working.
pub fn resume_backend(app: &AppHandle) {
    let state = app.state::<AppState>();
    state.quitting.store(false, Ordering::SeqCst);
    if lock(&state.backend).is_none() {
        spawn_launch(app.clone());
    }
}

/// The OS log folder for this app (it exists even when the data folder cannot be created).
fn logs_dir(app: &AppHandle) -> PathBuf {
    app.path()
        .app_log_dir()
        .unwrap_or_else(|_| std::env::temp_dir().join("Pisheyar"))
}

pub(crate) fn backend_exe(app: &AppHandle) -> Option<PathBuf> {
    if let Some(path) = std::env::var_os("PARDEH_BACKEND_BIN") {
        return Some(PathBuf::from(path)); // development override
    }
    let name = if cfg!(windows) {
        "pardeh-backend.exe"
    } else {
        "pardeh-backend"
    };
    let dir = app.path().resource_dir().ok()?;
    Some(dir.join("pardeh-backend").join(name))
}

#[tauri::command]
fn backend_status(state: tauri::State<'_, AppState>) -> Status {
    lock(&state.status).clone()
}

/// "Try again" on the error screen. Only acts on a failed start, so a double click cannot start two engines.
#[tauri::command]
fn retry_backend(app: AppHandle, state: tauri::State<'_, AppState>) {
    let mut status = lock(&state.status);
    if matches!(*status, Status::Failed { .. }) {
        *status = Status::Starting;
        drop(status);
        spawn_launch(app);
    }
}

#[tauri::command]
fn open_logs(app: AppHandle, state: tauri::State<'_, AppState>) -> Result<(), String> {
    let dir = lock(&state.logs_dir)
        .clone()
        .unwrap_or_else(|| logs_dir(&app));
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    app.opener()
        .open_path(dir.to_string_lossy(), None::<&str>)
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn app_version(app: AppHandle) -> String {
    app.package_info().version.to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_engine_origin_matches() {
        let origin = "http://127.0.0.1:4000";
        assert!(url_in_origin(
            &"http://127.0.0.1:4000/watch/1?t=3".parse().unwrap(),
            origin
        ));
        assert!(!url_in_origin(
            &"http://127.0.0.1:4001/".parse().unwrap(),
            origin
        )); // another local server
        assert!(!url_in_origin(
            &"http://localhost:4000/".parse().unwrap(),
            origin
        ));
        assert!(!url_in_origin(
            &"https://127.0.0.1:4000/".parse().unwrap(),
            origin
        ));
        assert!(!url_in_origin(
            &"http://127.0.0.1.evil.example:4000/".parse().unwrap(),
            origin
        ));
    }
}
