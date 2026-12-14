//! Application wiring: window, start-up state machine, commands for the start-up screen, shutdown.

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::Duration;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, RunEvent, Url, WebviewWindow, WindowEvent};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_window_state::{AppHandleExt, StateFlags};

use crate::backend::{Backend, BackendError};
use crate::{data_dir, job, tray};

pub const MAIN_WINDOW: &str = "main";
const STATUS_EVENT: &str = "backend-status";
const MONITOR_INTERVAL: Duration = Duration::from_millis(500);

/// What the start-up screen shows.
#[derive(Clone, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum Status {
    Starting,
    Ready,
    Failed { message: String },
}

pub struct AppState {
    status: Mutex<Status>,
    backend: Mutex<Option<Arc<Backend>>>,
    /// URL of the bundled start-up screen, to come back to when the engine fails.
    splash: Url,
    logs_dir: Mutex<Option<PathBuf>>,
    quitting: AtomicBool,
    /// Closing the window hides it to the tray; without a tray it must quit instead or the app is unreachable.
    pub tray_available: AtomicBool,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

pub fn run() {
    job::kill_children_on_exit();

    let builder = tauri::Builder::default()
        // A second launch only brings the existing window forward.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            show_main(app)
        }))
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_opener::init());
    #[cfg(feature = "updater")]
    let builder = builder.plugin(tauri_plugin_updater::Builder::new().build());

    builder
        .invoke_handler(tauri::generate_handler![
            backend_status,
            retry_backend,
            open_logs,
            app_version
        ])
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
            app.manage(AppState {
                status: Mutex::new(Status::Starting),
                backend: Mutex::new(None),
                splash: window.url()?,
                logs_dir: Mutex::new(None),
                quitting: AtomicBool::new(false),
                tray_available: AtomicBool::new(false),
            });
            match tray::create(app.handle()) {
                Ok(()) => app
                    .state::<AppState>()
                    .tray_available
                    .store(true, Ordering::SeqCst),
                Err(err) => eprintln!("tray icon unavailable: {err}"),
            }
            spawn_launch(app.handle().clone());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build the Oly desktop app")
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
    let logs = logs_dir(app);
    *lock(&state.logs_dir) = Some(logs.clone());
    let data = data_dir::override_dir(app);
    let started = backend_exe(app)
        .ok_or_else(|| BackendError::Missing(PathBuf::from("pardeh-backend")))
        .and_then(|exe| Backend::start(&exe, data.as_deref(), &logs));
    match started {
        Ok(backend) => {
            let backend = Arc::new(backend);
            if state.quitting.load(Ordering::SeqCst) {
                backend.stop();
                return;
            }
            *lock(&state.backend) = Some(Arc::clone(&backend));
            set_status(app, Status::Ready);
            navigate_to(app, backend.launch_url().parse().ok());
            monitor(app, &backend);
        }
        Err(err) => {
            eprintln!("engine start failed: {err}");
            set_status(
                app,
                Status::Failed {
                    message: err.to_string(),
                },
            );
        }
    }
}

/// Notice an engine that dies while the app runs and return to the start-up screen with an explanation.
fn monitor(app: &AppHandle, backend: &Arc<Backend>) {
    loop {
        thread::sleep(MONITOR_INTERVAL);
        let state = app.state::<AppState>();
        if backend.is_stopping() || state.quitting.load(Ordering::SeqCst) {
            return;
        }
        if let Some(status) = backend.exit_status() {
            *lock(&state.backend) = None;
            backend.stop(); // reaps stragglers (ffmpeg, yt-dlp)
            let message = format!("The Oly engine stopped unexpectedly ({status}).");
            set_status(app, Status::Failed { message });
            navigate_to(app, Some(state.splash.clone()));
            show_main(app);
            return;
        }
    }
}

fn set_status(app: &AppHandle, status: Status) {
    *lock(&app.state::<AppState>().status) = status.clone();
    let _ = app.emit(STATUS_EVENT, status);
}

fn navigate_to(app: &AppHandle, url: Option<Url>) {
    if let (Some(url), Some(window)) = (url, app.get_webview_window(MAIN_WINDOW)) {
        if let Err(err) = window.navigate(url) {
            eprintln!("navigation failed: {err}");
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
    let backend = lock(&state.backend).take();
    if let Some(backend) = backend {
        backend.stop();
    }
}

/// The OS log folder for this app (it exists even when the data folder cannot be created).
fn logs_dir(app: &AppHandle) -> PathBuf {
    app.path()
        .app_log_dir()
        .unwrap_or_else(|_| std::env::temp_dir().join("Oly"))
}

fn backend_exe(app: &AppHandle) -> Option<PathBuf> {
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
